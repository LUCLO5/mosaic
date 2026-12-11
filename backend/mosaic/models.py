"""Shared types: the kinds of data a source can provide and what a fetch returns."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

import pandas as pd


class DataKind(str, Enum):
    """A kind of data. Panels ask for kinds, never for a specific source."""

    PRICES = "prices"  # date, open, high, low, close, volume
    NEWS = "news"  # published, title, url, source, sentiment, label
    OPTIONS = "options"  # contract, expiration, strike, type, volume, open_interest, iv, ...
    INSIDER = "insider"  # filed, transaction_date, owner, title, code, shares, price, value, url
    CONGRESS = "congress"  # filed, transaction_date, politician, chamber, party, type, amount_min, amount_max
    EARNINGS = "earnings"  # fiscal_end, reported, eps, estimate, surprise_pct, report_time
    FINANCIALS = "financials"  # one row per fiscal year, see sources/edgar.py
    ODDS = "odds"  # venue, question, yes_price, volume, end_date, url
    IMAGERY = "imagery"  # archive_id, captured, provider, resolution, cloud_pct, thumbnail, ...
    POSITIONS = "positions"  # symbol, qty, avg_entry, market_value, unrealized_pl, ...


# Kinds where every enabled provider is queried and the rows are combined.
MERGE_KINDS = frozenset({DataKind.ODDS})


@dataclass
class Result:
    kind: DataKind
    source: str
    fetched_at: datetime
    data: pd.DataFrame
    cached: bool = False


class SourceUnavailable(Exception):
    """No enabled source provides this kind of data (usually a missing API key)."""

    def __init__(self, kind: DataKind, hint: str = ""):
        self.kind = kind
        self.hint = hint
        super().__init__(f"No enabled source provides '{kind.value}'. {hint}".strip())


class SourceError(Exception):
    """Every provider for a kind failed. `errors` maps source name to message."""

    def __init__(self, kind: DataKind, errors: dict[str, str]):
        self.kind = kind
        self.errors = errors
        detail = "; ".join(f"{k}: {v}" for k, v in errors.items())
        super().__init__(f"All sources failed for '{kind.value}': {detail}")


class NotFound(Exception):
    """The symbol (or other identifier) does not exist at the source."""
