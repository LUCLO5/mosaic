"""Built-in signals. Each turns raw data into the dates an event became public.

No look-ahead: insider buys count from the Form 4 filing date, congressional trades from the
disclosure filing date, earnings from the report date. The back-test then enters at the first
close strictly after that date.

Add your own: write a function `(data, **params) -> list[str]` and register a `SignalSpec`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable

import pandas as pd

from mosaic.models import DataKind


@dataclass(frozen=True)
class Param:
    label: str
    default: float
    min: float
    max: float
    step: float = 1


@dataclass(frozen=True)
class SignalSpec:
    id: str
    name: str
    description: str
    needs: tuple[DataKind, ...]
    params: dict[str, Param] = field(default_factory=dict)
    fn: Callable[..., list[str]] | None = None

    def to_json(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "needs": [k.value for k in self.needs],
            "params": {k: vars(p) for k, p in self.params.items()},
        }


def _cluster(df: pd.DataFrame, who: str, min_count: int, window_days: int) -> list[str]:
    """Dates (by `filed`) when at least `min_count` distinct people acted within `window_days`.

    After an event fires, the next one needs a fresh window, so one cluster fires once.
    """
    if df.empty:
        return []
    df = df.dropna(subset=["filed"]).sort_values("filed")
    events: list[str] = []
    last_event: date | None = None
    rows = list(df[["filed", who]].itertuples(index=False))
    for i, (filed, _) in enumerate(rows):
        day = date.fromisoformat(str(filed)[:10])
        if last_event and day - last_event <= timedelta(days=window_days):
            continue
        start = day - timedelta(days=window_days)
        people = {p for f, p in rows[: i + 1] if date.fromisoformat(str(f)[:10]) >= start}
        if len(people) >= min_count:
            events.append(day.isoformat())
            last_event = day
    return events


def insider_cluster(data: dict, min_insiders: float = 3, window_days: float = 30) -> list[str]:
    df = data[DataKind.INSIDER]
    buys = df[df["code"] == "P"]
    return _cluster(buys, "owner", int(min_insiders), int(window_days))


def congress_buys(data: dict, min_politicians: float = 2, window_days: float = 30) -> list[str]:
    df = data[DataKind.CONGRESS]
    buys = df[df["type"].str.upper() == "BUY"]
    return _cluster(buys, "politician", int(min_politicians), int(window_days))


def earnings_surprise(data: dict, min_surprise_pct: float = 5) -> list[str]:
    df = data[DataKind.EARNINGS].dropna(subset=["surprise_pct", "reported"])
    hits = df[df["surprise_pct"] >= min_surprise_pct]
    return sorted(str(d)[:10] for d in hits["reported"])


def volume_spike(data: dict, multiple: float = 3, lookback_days: float = 20) -> list[str]:
    df = data[DataKind.PRICES].sort_values("date").reset_index(drop=True)
    lookback = int(lookback_days)
    avg_before = df["volume"].shift(1).rolling(lookback, min_periods=lookback).mean()
    hits = df[df["volume"] >= multiple * avg_before]
    return list(hits["date"].astype(str))


SIGNALS: dict[str, SignalSpec] = {
    s.id: s
    for s in [
        SignalSpec(
            "insider_cluster",
            "Insider cluster buys",
            "Several different insiders buy shares on the open market (Form 4 code P) within a short "
            "window. Dated by the filing that completed the cluster.",
            (DataKind.INSIDER,),
            {"min_insiders": Param("Distinct insiders", 3, 2, 10), "window_days": Param("Window (days)", 30, 5, 120)},
            insider_cluster,
        ),
        SignalSpec(
            "congress_buys",
            "Congressional buys",
            "Members of Congress disclose purchases of the stock. Dated by the disclosure filing date, "
            "which is often weeks after the trade.",
            (DataKind.CONGRESS,),
            {"min_politicians": Param("Distinct members", 2, 1, 10), "window_days": Param("Window (days)", 30, 5, 120)},
            congress_buys,
        ),
        SignalSpec(
            "earnings_surprise",
            "Earnings beat",
            "Reported EPS beats the consensus estimate by at least this much. Tests post-earnings drift.",
            (DataKind.EARNINGS,),
            {"min_surprise_pct": Param("Minimum surprise (%)", 5, 0, 100, 0.5)},
            earnings_surprise,
        ),
        SignalSpec(
            "volume_spike",
            "Volume spike",
            "Daily volume reaches a multiple of its average over the previous trading days.",
            (DataKind.PRICES,),
            {"multiple": Param("Multiple of average", 3, 1.5, 10, 0.5), "lookback_days": Param("Lookback (days)", 20, 5, 120)},
            volume_spike,
        ),
    ]
}


def find_events(signal_id: str, data: dict, **params) -> list[str]:
    spec = SIGNALS[signal_id]
    clean = {k: float(v) for k, v in params.items() if k in spec.params}
    return spec.fn(data, **clean)
