"""Alpaca: your positions (read-only) and adjusted daily bars from the free IEX feed.

Mosaic only calls GET endpoints. It never places, changes or cancels an order.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from mosaic.http import request
from mosaic.models import DataKind
from mosaic.sources.base import Source

POSITION_COLUMNS = ["symbol", "qty", "side", "avg_entry", "current_price", "market_value",
                    "cost_basis", "unrealized_pl", "unrealized_plpc"]


def parse_positions(payload: list[dict], symbol: str | None = None) -> pd.DataFrame:
    rows = [
        {
            "symbol": p.get("symbol"),
            "qty": float(p.get("qty") or 0),
            "side": p.get("side"),
            "avg_entry": float(p.get("avg_entry_price") or 0),
            "current_price": float(p.get("current_price") or 0),
            "market_value": float(p.get("market_value") or 0),
            "cost_basis": float(p.get("cost_basis") or 0),
            "unrealized_pl": float(p.get("unrealized_pl") or 0),
            "unrealized_plpc": float(p.get("unrealized_plpc") or 0),
        }
        for p in payload
        if symbol is None or p.get("symbol") == symbol
    ]
    return pd.DataFrame(rows, columns=POSITION_COLUMNS)


def parse_bars(bars: list[dict]) -> pd.DataFrame:
    rows = [
        {"date": b["t"][:10], "open": b["o"], "high": b["h"], "low": b["l"], "close": b["c"], "volume": b["v"]}
        for b in bars
    ]
    return pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])


class AlpacaSource(Source):
    name = "alpaca"
    provides = frozenset({DataKind.POSITIONS, DataKind.PRICES})
    setup_hint = "Add ALPACA_KEY_ID and ALPACA_SECRET_KEY (paper keys work)."

    @classmethod
    def enabled(cls, settings) -> bool:
        return bool(settings.alpaca_key_id and settings.alpaca_secret_key)

    @property
    def _headers(self) -> dict:
        return {
            "APCA-API-KEY-ID": self.settings.alpaca_key_id,
            "APCA-API-SECRET-KEY": self.settings.alpaca_secret_key,
        }

    @property
    def _trading_base(self) -> str:
        return "https://paper-api.alpaca.markets" if self.settings.alpaca_paper else "https://api.alpaca.markets"

    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        if kind is DataKind.POSITIONS:
            resp = await request(self.http, "GET", f"{self._trading_base}/v2/positions", headers=self._headers)
            return parse_positions(resp.json(), symbol)
        if kind is DataKind.PRICES:
            start = (date.today() - timedelta(days=365 * int(params.get("years", 10)))).isoformat()
            bars: list[dict] = []
            token = None
            while True:
                q = {"timeframe": "1Day", "start": start, "limit": 10000, "adjustment": "all", "feed": "iex"}
                if token:
                    q["page_token"] = token
                resp = await request(
                    self.http, "GET", f"https://data.alpaca.markets/v2/stocks/{symbol}/bars",
                    params=q, headers=self._headers,
                )
                data = resp.json()
                bars.extend(data.get("bars") or [])
                token = data.get("next_page_token")
                if not token:
                    break
            return parse_bars(bars)
        raise ValueError(kind)
