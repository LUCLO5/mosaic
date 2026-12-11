"""Event study: what happened to the stock, relative to a benchmark, after each signal event."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

DEFAULT_HORIZONS = (5, 20, 60)
SMALL_SAMPLE = 10


@dataclass
class EventOutcome:
    event_date: str
    entry_date: str
    entry_price: float
    returns: dict[int, float] = field(default_factory=dict)  # horizon -> stock return
    excess: dict[int, float] = field(default_factory=dict)  # horizon -> stock minus benchmark


@dataclass
class HorizonStats:
    horizon: int
    n: int
    hit_rate: float | None
    avg_return: float | None
    avg_excess: float | None
    median_excess: float | None
    sharpe: float | None  # annualised: mean / std of excess * sqrt(252 / horizon)
    max_drawdown: float | None  # of the equity curve compounding each event's excess in order


@dataclass
class BacktestResult:
    events: list[EventOutcome]
    stats: list[HorizonStats]
    warnings: list[str]

    def to_json(self) -> dict:
        return {
            "events": [
                {**asdict(e), "returns": {str(k): v for k, v in e.returns.items()},
                 "excess": {str(k): v for k, v in e.excess.items()}}
                for e in self.events
            ],
            "stats": [asdict(s) for s in self.stats],
            "warnings": self.warnings,
        }


def _max_drawdown(excess: list[float]) -> float:
    equity = np.cumprod(np.concatenate([[1.0], 1 + np.array(excess)]))
    peaks = np.maximum.accumulate(equity)
    return float((equity / peaks - 1).min())


def _stats(horizon: int, rets: list[float], excess: list[float]) -> HorizonStats:
    n = len(excess)
    if n == 0:
        return HorizonStats(horizon, 0, None, None, None, None, None, None)
    ex = np.array(excess)
    sharpe = None
    if n >= 2:
        sd = ex.std(ddof=1)
        if sd > 0:
            sharpe = float(ex.mean() / sd * math.sqrt(252 / horizon))
    return HorizonStats(
        horizon=horizon,
        n=n,
        hit_rate=float((ex > 0).mean()),
        avg_return=float(np.mean(rets)),
        avg_excess=float(ex.mean()),
        median_excess=float(np.median(ex)),
        sharpe=sharpe,
        max_drawdown=_max_drawdown(excess),
    )


def event_study(
    prices: pd.DataFrame,
    benchmark: pd.DataFrame,
    event_dates: list[str],
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
) -> BacktestResult:
    """`prices` and `benchmark` need `date` (ISO string) and `close`.

    For each event, enter at the first close strictly after the event date (no look-ahead), and
    measure the return `h` trading days later, for the stock and the benchmark.
    """
    stock = prices[["date", "close"]].dropna().sort_values("date")
    bench = benchmark[["date", "close"]].dropna().sort_values("date")
    joined = stock.merge(bench, on="date", suffixes=("", "_bench")).reset_index(drop=True)
    dates = joined["date"].astype(str).to_numpy()
    close = joined["close"].to_numpy(dtype=float)
    bclose = joined["close_bench"].to_numpy(dtype=float)

    outcomes: list[EventOutcome] = []
    seen_entries: set[int] = set()
    for ev in sorted(set(event_dates)):
        i = int(np.searchsorted(dates, ev, side="right"))
        if i >= len(dates) or i in seen_entries:
            continue
        seen_entries.add(i)
        out = EventOutcome(event_date=ev, entry_date=str(dates[i]), entry_price=float(close[i]))
        for h in horizons:
            if i + h < len(dates):
                r = close[i + h] / close[i] - 1
                b = bclose[i + h] / bclose[i] - 1
                out.returns[h] = float(r)
                out.excess[h] = float(r - b)
        outcomes.append(out)

    stats = []
    for h in horizons:
        done = [o for o in outcomes if h in o.excess]
        stats.append(_stats(h, [o.returns[h] for o in done], [o.excess[h] for o in done]))

    warnings = []
    if not outcomes:
        warnings.append("No events found in this date range.")
    elif len(outcomes) < SMALL_SAMPLE:
        warnings.append(
            f"Small sample: {len(outcomes)} events. Treat these numbers as anecdotes, not evidence."
        )
    if len(joined) and len(joined) < len(stock) * 0.9:
        warnings.append("Benchmark history is shorter than the stock's; early events were skipped.")
    return BacktestResult(outcomes, stats, warnings)
