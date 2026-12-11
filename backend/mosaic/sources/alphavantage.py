"""Alpha Vantage: daily prices, news sentiment, options chain, earnings surprises, congressional trades.

Free key: https://www.alphavantage.co/support/#api-key (25 requests a day, so Mosaic caches hard).
Alpha Vantage's terms do not allow republishing its data, so it never feeds the public demo.
"""

from __future__ import annotations

import pandas as pd

from mosaic.http import request
from mosaic.models import DataKind, NotFound
from mosaic.sources.base import Source

BASE = "https://www.alphavantage.co/query"


class AlphaVantageError(Exception):
    pass


def _num(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _check(payload: dict, symbol: str) -> dict:
    """Alpha Vantage reports errors inside a 200 response."""
    if "Error Message" in payload:
        raise NotFound(f"Alpha Vantage does not know {symbol}")
    for key in ("Note", "Information"):
        if key in payload and len(payload) == 1:
            raise AlphaVantageError(payload[key])
    return payload


def parse_daily(payload: dict) -> pd.DataFrame:
    series = payload.get("Time Series (Daily)", {})
    rows = [
        {
            "date": day,
            "open": _num(v.get("1. open")),
            "high": _num(v.get("2. high")),
            "low": _num(v.get("3. low")),
            "close": _num(v.get("4. close")),
            "volume": _num(v.get("5. volume")),
        }
        for day, v in series.items()
    ]
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
    return df.sort_values("date", ignore_index=True)


def parse_news(payload: dict, symbol: str) -> pd.DataFrame:
    rows = []
    for item in payload.get("feed", []):
        ticker = next((t for t in item.get("ticker_sentiment", []) if t.get("ticker") == symbol), {})
        published = item.get("time_published", "")
        if len(published) >= 15:  # 20261211T134500 -> 2026-12-11T13:45:00
            published = f"{published[0:4]}-{published[4:6]}-{published[6:8]}T{published[9:11]}:{published[11:13]}:{published[13:15]}"
        rows.append(
            {
                "published": published,
                "title": item.get("title"),
                "url": item.get("url"),
                "source": item.get("source"),
                "summary": item.get("summary"),
                "sentiment": _num(ticker.get("ticker_sentiment_score", item.get("overall_sentiment_score"))),
                "label": ticker.get("ticker_sentiment_label", item.get("overall_sentiment_label")),
                "relevance": _num(ticker.get("relevance_score")),
            }
        )
    cols = ["published", "title", "url", "source", "summary", "sentiment", "label", "relevance"]
    return pd.DataFrame(rows, columns=cols)


def parse_options(payload: dict) -> pd.DataFrame:
    rows = [
        {
            "contract": c.get("contractID"),
            "date": c.get("date"),
            "expiration": c.get("expiration"),
            "strike": _num(c.get("strike")),
            "type": c.get("type"),
            "last": _num(c.get("last")),
            "bid": _num(c.get("bid")),
            "ask": _num(c.get("ask")),
            "volume": _num(c.get("volume")),
            "open_interest": _num(c.get("open_interest")),
            "iv": _num(c.get("implied_volatility")),
            "delta": _num(c.get("delta")),
        }
        for c in payload.get("data", [])
    ]
    cols = ["contract", "date", "expiration", "strike", "type", "last", "bid", "ask",
            "volume", "open_interest", "iv", "delta"]
    return pd.DataFrame(rows, columns=cols)


def parse_earnings(payload: dict) -> pd.DataFrame:
    rows = [
        {
            "fiscal_end": q.get("fiscalDateEnding"),
            "reported": q.get("reportedDate"),
            "eps": _num(q.get("reportedEPS")),
            "estimate": _num(q.get("estimatedEPS")),
            "surprise_pct": _num(q.get("surprisePercentage")),
            "report_time": q.get("reportTime"),
        }
        for q in payload.get("quarterlyEarnings", [])
    ]
    cols = ["fiscal_end", "reported", "eps", "estimate", "surprise_pct", "report_time"]
    return pd.DataFrame(rows, columns=cols).sort_values("reported", ignore_index=True)


def parse_congress(payload: dict) -> pd.DataFrame:
    rows = [
        {
            "filed": t.get("filed_date"),
            "transaction_date": t.get("transaction_date"),
            "politician": t.get("politician_canonical") or t.get("politician"),
            "chamber": t.get("chamber"),
            "party": t.get("party"),
            "state": t.get("state"),
            "type": (t.get("transaction_type") or "").upper(),
            "amount_min": _num(t.get("amount_min")),
            "amount_max": _num(t.get("amount_max")),
            "owner": t.get("owner_code"),
        }
        for t in payload.get("trades", [])
    ]
    cols = ["filed", "transaction_date", "politician", "chamber", "party", "state", "type",
            "amount_min", "amount_max", "owner"]
    df = pd.DataFrame(rows, columns=cols)
    return df.sort_values("filed", ascending=False, ignore_index=True)


class AlphaVantageSource(Source):
    name = "alpha_vantage"
    provides = frozenset(
        {DataKind.PRICES, DataKind.NEWS, DataKind.OPTIONS, DataKind.EARNINGS, DataKind.CONGRESS}
    )
    setup_hint = "Add ALPHAVANTAGE_API_KEY (free at alphavantage.co)."

    @classmethod
    def enabled(cls, settings) -> bool:
        return bool(settings.alphavantage_api_key)

    async def _query(self, for_symbol: str, **params) -> dict:
        resp = await request(
            self.http, "GET", BASE, params={**params, "apikey": self.settings.alphavantage_api_key}
        )
        return _check(resp.json(), for_symbol)

    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        if kind is DataKind.PRICES:
            try:
                payload = await self._query(symbol, function="TIME_SERIES_DAILY", symbol=symbol, outputsize="full")
            except AlphaVantageError:
                # Full history is a premium feature on some keys; fall back to the last 100 days.
                payload = await self._query(symbol, function="TIME_SERIES_DAILY", symbol=symbol, outputsize="compact")
            return parse_daily(payload)
        if kind is DataKind.NEWS:
            payload = await self._query(symbol, function="NEWS_SENTIMENT", tickers=symbol, limit=50, sort="LATEST")
            return parse_news(payload, symbol)
        if kind is DataKind.OPTIONS:
            return parse_options(await self._query(symbol, function="HISTORICAL_OPTIONS", symbol=symbol))
        if kind is DataKind.EARNINGS:
            return parse_earnings(await self._query(symbol, function="EARNINGS", symbol=symbol))
        if kind is DataKind.CONGRESS:
            return parse_congress(await self._query(symbol, function="CONGRESS_TRADES", symbol=symbol))
        raise ValueError(kind)
