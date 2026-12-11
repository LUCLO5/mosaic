"""Synthetic data so anyone can try Mosaic with no keys (MOSAIC_SAMPLE_DATA=true).

Everything here is randomly generated from the ticker symbol and labeled "sample" in the UI.
It has no real-world meaning and no signal has been planted in it.
"""

from __future__ import annotations

import hashlib
from datetime import date, timedelta

import numpy as np
import pandas as pd

from mosaic.models import DataKind
from mosaic.sources.base import Source

YEARS = 4
FIRST_NAMES = ["Avery", "Jordan", "Morgan", "Riley", "Casey", "Taylor", "Quinn", "Reese"]
LAST_NAMES = ["Hale", "Ortiz", "Brooks", "Nguyen", "Patel", "Kim", "Shaw", "Ellis"]
TITLES = ["CEO", "CFO", "Director", "Director", "COO", "General Counsel", "Director", "CTO"]
POLITICIANS = [("Sam Rivera", "HOUSE", "D"), ("Pat Collins", "SENATE", "R"), ("Lee Warren", "HOUSE", "R"),
               ("Dana Fox", "HOUSE", "D"), ("Chris Hart", "SENATE", "D")]


def _rng(symbol: str, salt: str = "") -> np.random.Generator:
    seed = int(hashlib.sha256(f"{symbol}|{salt}".encode()).hexdigest()[:8], 16)
    return np.random.default_rng(seed)


def _business_days(end: date, years: int = YEARS) -> pd.DatetimeIndex:
    return pd.bdate_range(end=end, periods=252 * years)


def sample_prices(symbol: str, end: date | None = None) -> pd.DataFrame:
    end = end or date.today()
    days = _business_days(end)
    n = len(days)
    market = _rng("SPY", "returns").normal(0.0003, 0.011, n)
    if symbol == "SPY":
        rets, start, base_vol = market, 400.0, 70e6
    else:
        r = _rng(symbol, "returns")
        beta = 0.8 + r.random() * 0.8
        rets = beta * market + r.normal(0.0001, 0.014, n)
        start, base_vol = 20 + r.random() * 280, 2e6 + r.random() * 30e6
    close = start * np.exp(np.cumsum(rets))
    r = _rng(symbol, "ohlc")
    spread = np.abs(r.normal(0, 0.008, n))
    open_ = close * (1 + r.normal(0, 0.004, n))
    volume = base_vol * np.exp(r.normal(0, 0.35, n))
    spikes = r.random(n) < 0.02
    volume[spikes] *= 3 + r.random(spikes.sum()) * 3
    return pd.DataFrame(
        {
            "date": days.strftime("%Y-%m-%d"),
            "open": open_.round(2),
            "high": (np.maximum(open_, close) * (1 + spread)).round(2),
            "low": (np.minimum(open_, close) * (1 - spread)).round(2),
            "close": close.round(2),
            "volume": volume.round(0),
        }
    )


def sample_insider(symbol: str, end: date | None = None) -> pd.DataFrame:
    end = end or date.today()
    r = _rng(symbol, "insider")
    people = [(f"{FIRST_NAMES[i]} {LAST_NAMES[(i * 3) % 8]}", TITLES[i]) for i in range(8)]
    rows = []
    # Routine sales spread across the period
    for _ in range(30):
        d = end - timedelta(days=int(r.integers(5, 365 * YEARS)))
        who, title = people[int(r.integers(0, 8))]
        rows.append((d, who, title, "S", "D", float(r.integers(1, 40) * 500)))
    # A few clusters of open-market purchases by several insiders
    for _ in range(4):
        anchor = end - timedelta(days=int(r.integers(30, 365 * YEARS)))
        for who, title in [people[i] for i in r.choice(8, size=int(r.integers(2, 5)), replace=False)]:
            d = anchor + timedelta(days=int(r.integers(0, 20)))
            rows.append((d, who, title, "P", "A", float(r.integers(1, 20) * 250)))
    prices = sample_prices(symbol, end).set_index("date")["close"]
    out = []
    for d, who, title, code, ad, shares in rows:
        if d > end:
            continue
        before = prices[prices.index <= d.isoformat()]
        px = float(before.iloc[-1]) if len(before) else float(prices.iloc[0])
        filed = d + timedelta(days=int(r.integers(1, 3)))
        out.append(
            {
                "filed": min(filed, end).isoformat(), "transaction_date": d.isoformat(), "owner": who,
                "title": title, "code": code, "acquired_disposed": ad, "shares": shares, "price": round(px, 2),
                "value": round(shares * px, 2), "security": "Common Stock", "accession": "sample", "url": "",
            }
        )
    return pd.DataFrame(out).sort_values(["filed", "transaction_date"], ascending=False, ignore_index=True)


def sample_congress(symbol: str, end: date | None = None) -> pd.DataFrame:
    end = end or date.today()
    r = _rng(symbol, "congress")
    rows = []
    for _ in range(24):
        name, chamber, party = POLITICIANS[int(r.integers(0, len(POLITICIANS)))]
        d = end - timedelta(days=int(r.integers(40, 365 * YEARS)))
        lo = [1001, 15001, 50001, 100001][int(r.integers(0, 4))]
        rows.append(
            {
                "filed": (d + timedelta(days=int(r.integers(10, 45)))).isoformat(),
                "transaction_date": d.isoformat(), "politician": name, "chamber": chamber, "party": party,
                "state": "", "type": "BUY" if r.random() < 0.55 else "SELL",
                "amount_min": float(lo), "amount_max": float({1001: 15000, 15001: 50000, 50001: 100000, 100001: 250000}[lo]),
                "owner": "SELF",
            }
        )
    return pd.DataFrame(rows).sort_values("filed", ascending=False, ignore_index=True)


def sample_earnings(symbol: str, end: date | None = None) -> pd.DataFrame:
    end = end or date.today()
    r = _rng(symbol, "earnings")
    rows = []
    eps = 0.5 + r.random() * 2
    for q in range(4 * YEARS, 0, -1):
        fiscal_end = end - timedelta(days=91 * q + 30)
        est = round(eps * (1 + r.normal(0.02, 0.03)), 2)
        actual = round(est * (1 + r.normal(0.03, 0.08)), 2)
        rows.append(
            {
                "fiscal_end": fiscal_end.isoformat(), "reported": (fiscal_end + timedelta(days=28)).isoformat(),
                "eps": actual, "estimate": est, "surprise_pct": round((actual - est) / abs(est) * 100, 2),
                "report_time": "post-market",
            }
        )
        eps = actual
    return pd.DataFrame(rows)


def sample_financials(symbol: str, end: date | None = None) -> pd.DataFrame:
    end = end or date.today()
    r = _rng(symbol, "financials")
    revenue = 5e9 + r.random() * 50e9
    rows = []
    for i in range(6):
        fy = end.year - 6 + i
        revenue *= 1 + r.normal(0.07, 0.05)
        assets = revenue * (1.2 + r.random() * 0.3)
        ni = revenue * (0.08 + r.normal(0, 0.03))
        values = {
            "revenue": revenue, "cogs": revenue * (0.55 + r.normal(0, 0.02)),
            "sga": revenue * (0.18 + r.normal(0, 0.01)), "net_income": ni,
            "cfo": ni * (1.1 + r.normal(0, 0.25)), "depreciation": revenue * 0.04,
            "receivables": revenue * (0.12 + r.normal(0, 0.02)), "current_assets": assets * 0.35,
            "ppe": assets * 0.25, "total_assets": assets, "current_liabilities": assets * 0.22,
            "long_term_debt": assets * (0.25 + r.normal(0, 0.03)), "securities": assets * 0.05,
        }
        row = {"fiscal_end": f"{fy}-12-31", "fiscal_year": fy, "cik": None}
        for k, v in values.items():
            row.update({k: round(float(v), 0), f"{k}__tag": "sample", f"{k}__accn": None, f"{k}__filed": None})
        rows.append(row)
    return pd.DataFrame(rows)


def sample_news(symbol: str, end: date | None = None) -> pd.DataFrame:
    end = end or date.today()
    r = _rng(symbol, "news")
    topics = ["guidance", "a new product line", "supply chain", "a partnership", "margins", "buybacks",
              "an analyst upgrade", "regulatory review", "hiring plans", "a data center build-out"]
    rows = []
    for i in range(12):
        s = float(np.clip(r.normal(0.08, 0.22), -0.8, 0.8))
        label = "Bullish" if s > 0.35 else "Somewhat-Bullish" if s > 0.15 else "Bearish" if s < -0.35 else "Somewhat-Bearish" if s < -0.15 else "Neutral"
        rows.append(
            {
                "published": f"{(end - timedelta(days=i // 2)).isoformat()}T{10 + i % 8:02d}:00:00",
                "title": f"Sample headline: {symbol} and {topics[i % len(topics)]}",
                "url": "", "source": "Sample Wire", "summary": "Synthetic article for trying Mosaic.",
                "sentiment": round(s, 3), "label": label, "relevance": round(0.3 + r.random() * 0.7, 3),
            }
        )
    return pd.DataFrame(rows)


def sample_options(symbol: str, end: date | None = None) -> pd.DataFrame:
    end = end or date.today()
    spot = float(sample_prices(symbol, end)["close"].iloc[-1])
    r = _rng(symbol, "options")
    rows = []
    for weeks in (1, 4, 12):
        exp = end + timedelta(weeks=weeks)
        for k in np.linspace(0.8, 1.2, 9):
            strike = round(spot * k, 0)
            for typ in ("call", "put"):
                moneyness = abs(k - 1)
                rows.append(
                    {
                        "contract": f"{symbol}{exp:%y%m%d}{typ[0].upper()}{int(strike * 1000):08d}",
                        "date": end.isoformat(), "expiration": exp.isoformat(), "strike": strike, "type": typ,
                        "last": None, "bid": None, "ask": None,
                        "volume": float(r.integers(10, 5000) * (1.3 if typ == "put" else 1)),
                        "open_interest": float(r.integers(100, 40000)),
                        "iv": round(0.28 + moneyness * 0.5 + weeks * 0.002 + r.normal(0, 0.01), 4),
                        "delta": None,
                    }
                )
    return pd.DataFrame(rows)


def sample_odds(symbol: str, company: str | None) -> pd.DataFrame:
    r = _rng(symbol, "odds")
    name = company or symbol
    qs = [f"Will {name} beat earnings estimates next quarter?", f"Will {name} announce a stock split this year?",
          f"Will {name} close the year above its 2025 high?"]
    return pd.DataFrame(
        [{"venue": "Sample", "question": q, "yes_price": round(float(r.random()), 2),
          "volume": float(r.integers(1, 500) * 1000), "end_date": "", "url": ""} for q in qs]
    )


def sample_positions(symbol: str) -> pd.DataFrame:
    spot = float(sample_prices(symbol)["close"].iloc[-1])
    entry = round(spot * 0.92, 2)
    qty = 10.0
    return pd.DataFrame(
        [{"symbol": symbol, "qty": qty, "side": "long", "avg_entry": entry, "current_price": spot,
          "market_value": round(qty * spot, 2), "cost_basis": round(qty * entry, 2),
          "unrealized_pl": round(qty * (spot - entry), 2), "unrealized_plpc": round(spot / entry - 1, 4)}]
    )


class SampleSource(Source):
    name = "sample"
    provides = frozenset(set(DataKind) - {DataKind.IMAGERY})
    setup_hint = "Sample data is on. Add real keys in .env and set MOSAIC_SAMPLE_DATA=false."

    @classmethod
    def enabled(cls, settings) -> bool:
        return settings.sample_data

    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        if kind is DataKind.PRICES:
            return sample_prices(symbol)
        if kind is DataKind.INSIDER:
            return sample_insider(symbol)
        if kind is DataKind.CONGRESS:
            return sample_congress(symbol)
        if kind is DataKind.EARNINGS:
            return sample_earnings(symbol)
        if kind is DataKind.FINANCIALS:
            return sample_financials(symbol)
        if kind is DataKind.NEWS:
            return sample_news(symbol)
        if kind is DataKind.OPTIONS:
            return sample_options(symbol)
        if kind is DataKind.ODDS:
            return sample_odds(symbol, params.get("company"))
        if kind is DataKind.POSITIONS:
            return sample_positions(symbol)
        raise ValueError(kind)
