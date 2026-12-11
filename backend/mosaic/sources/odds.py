"""Prediction-market odds that mention a company, from Polymarket and Kalshi public APIs.

Both APIs are public and need no key. The API passes `company` (a short company name) so the
search finds markets that name the business, not just its ticker.
"""

from __future__ import annotations

import json
import re
import time

import pandas as pd

from mosaic.http import request
from mosaic.models import DataKind
from mosaic.sources.base import Source

ODDS_COLUMNS = ["venue", "question", "yes_price", "volume", "end_date", "url"]


def _mentions(text: str, terms: list[str]) -> bool:
    return any(re.search(rf"\b{re.escape(t)}\b", text, re.IGNORECASE) for t in terms if t)


def _terms(symbol: str, company: str | None) -> list[str]:
    terms = [company] if company else []
    if len(symbol) >= 3:  # two-letter tickers match too many words
        terms.append(symbol)
    return terms


def parse_polymarket(payload: dict, terms: list[str], limit: int = 12) -> pd.DataFrame:
    rows = []
    for event in payload.get("events", []):
        if event.get("closed"):
            continue
        for m in event.get("markets", []):
            if m.get("closed") or m.get("active") is False:
                continue
            question = m.get("question") or event.get("title") or ""
            if not _mentions(f"{question} {event.get('title', '')}", terms):
                continue
            try:
                outcomes = json.loads(m.get("outcomes") or "[]")
                prices = [float(p) for p in json.loads(m.get("outcomePrices") or "[]")]
            except (ValueError, TypeError):
                continue
            if not prices or not outcomes or outcomes[0] != "Yes":
                continue
            rows.append(
                {
                    "venue": "Polymarket",
                    "question": question,
                    "yes_price": prices[0],
                    "volume": float(m.get("volume") or event.get("volume") or 0),
                    "end_date": (m.get("endDate") or event.get("endDate") or "")[:10],
                    "url": f"https://polymarket.com/event/{event.get('slug', '')}",
                }
            )
    df = pd.DataFrame(rows, columns=ODDS_COLUMNS)
    return df.sort_values("volume", ascending=False, ignore_index=True).head(limit)


def parse_kalshi(events: list[dict], terms: list[str], limit: int = 12) -> pd.DataFrame:
    rows = []
    for event in events:
        title = f"{event.get('title', '')} {event.get('sub_title', '')}"
        for m in event.get("markets", []):
            text = f"{title} {m.get('title', '')} {m.get('yes_sub_title', '')}"
            if not _mentions(text, terms):
                continue
            price = m.get("last_price_dollars")
            if price in (None, "", "0.0000"):
                bid, ask = m.get("yes_bid_dollars"), m.get("yes_ask_dollars")
                price = (float(bid) + float(ask)) / 2 if bid and ask else None
            if price is None:
                continue
            question = m.get("title") or event.get("title")
            if m.get("yes_sub_title") and m["yes_sub_title"] not in question:
                question = f"{question} ({m['yes_sub_title']})"
            rows.append(
                {
                    "venue": "Kalshi",
                    "question": question,
                    "yes_price": float(price),
                    "volume": float(m.get("volume_fp") or 0),
                    "end_date": (m.get("close_time") or "")[:10],
                    "url": f"https://kalshi.com/markets/{(event.get('series_ticker') or '').lower()}",
                }
            )
    df = pd.DataFrame(rows, columns=ODDS_COLUMNS)
    return df.sort_values("volume", ascending=False, ignore_index=True).head(limit)


class PolymarketSource(Source):
    name = "polymarket"
    provides = frozenset({DataKind.ODDS})

    @classmethod
    def enabled(cls, settings) -> bool:
        return settings.enable_polymarket

    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        company = params.get("company")
        terms = _terms(symbol, company)
        resp = await request(
            self.http,
            "GET",
            "https://gamma-api.polymarket.com/public-search",
            params={"q": company or symbol, "limit_per_type": 20, "events_status": "active"},
        )
        return parse_polymarket(resp.json(), terms)


class KalshiSource(Source):
    """Kalshi has no text search, so Mosaic scans open events (cached for 15 minutes) and filters."""

    name = "kalshi"
    provides = frozenset({DataKind.ODDS})
    BASE = "https://api.elections.kalshi.com/trade-api/v2/events"
    _events: list[dict] = []
    _loaded_at: float = 0.0

    @classmethod
    def enabled(cls, settings) -> bool:
        return settings.enable_kalshi

    async def _open_events(self, max_pages: int = 5) -> list[dict]:
        if KalshiSource._events and time.time() - KalshiSource._loaded_at < 900:
            return KalshiSource._events
        events: list[dict] = []
        cursor = None
        for _ in range(max_pages):
            params = {"status": "open", "with_nested_markets": "true", "limit": 200}
            if cursor:
                params["cursor"] = cursor
            data = (await request(self.http, "GET", self.BASE, params=params)).json()
            events.extend(data.get("events", []))
            cursor = data.get("cursor")
            if not cursor:
                break
        KalshiSource._events, KalshiSource._loaded_at = events, time.time()
        return events

    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        return parse_kalshi(await self._open_events(), _terms(symbol, params.get("company")))
