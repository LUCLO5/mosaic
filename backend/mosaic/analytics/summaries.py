"""One-line summaries shown at the top of ticker-page panels."""

from __future__ import annotations

import pandas as pd


def options_summary(chain: pd.DataFrame, spot: float | None = None) -> dict:
    """Put/call ratios and at-the-money implied volatility for the nearest expiration."""
    if chain.empty:
        return {}
    calls, puts = chain[chain["type"] == "call"], chain[chain["type"] == "put"]
    out: dict = {"as_of": str(chain["date"].dropna().max()) if "date" in chain else None}
    if calls["volume"].sum() > 0:
        out["put_call_volume"] = float(puts["volume"].sum() / calls["volume"].sum())
    if calls["open_interest"].sum() > 0:
        out["put_call_oi"] = float(puts["open_interest"].sum() / calls["open_interest"].sum())
    upcoming = chain.dropna(subset=["iv"])
    if out.get("as_of"):
        upcoming = upcoming[upcoming["expiration"] > out["as_of"]]
    if not upcoming.empty:
        nearest = upcoming[upcoming["expiration"] == upcoming["expiration"].min()]
        if spot is None:
            spot = float(nearest["strike"].median())
        atm = nearest.iloc[(nearest["strike"] - spot).abs().argsort()[:2]]
        out["atm_iv"] = float(atm["iv"].mean())
        out["nearest_expiration"] = str(nearest["expiration"].iloc[0])
    return out


def news_summary(news: pd.DataFrame) -> dict:
    if news.empty or news["sentiment"].dropna().empty:
        return {}
    s = news["sentiment"].dropna()
    return {"articles": int(len(news)), "avg_sentiment": float(s.mean()),
            "bullish_share": float((s >= 0.15).mean()), "bearish_share": float((s <= -0.15).mean())}


def insider_summary(df: pd.DataFrame, days: int = 180) -> dict:
    if df.empty:
        return {}
    cutoff = (pd.Timestamp.today() - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    recent = df[df["filed"] >= cutoff]
    buys, sells = recent[recent["code"] == "P"], recent[recent["code"] == "S"]
    return {"window_days": days, "buyers": int(buys["owner"].nunique()), "sellers": int(sells["owner"].nunique()),
            "buy_value": float(buys["value"].fillna(0).sum()), "sell_value": float(sells["value"].fillna(0).sum())}


def congress_summary(df: pd.DataFrame, days: int = 365) -> dict:
    if df.empty:
        return {}
    cutoff = (pd.Timestamp.today() - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    recent = df[df["filed"] >= cutoff]
    return {"window_days": days, "buys": int((recent["type"] == "BUY").sum()),
            "sells": int((recent["type"] == "SELL").sum()), "members": int(recent["politician"].nunique())}


def price_summary(prices: pd.DataFrame) -> dict:
    if prices.empty:
        return {}
    p = prices.sort_values("date")
    last, close = p.iloc[-1], p["close"]
    out = {"last": float(last["close"]), "as_of": str(last["date"])}
    for label, n in (("1d", 1), ("1m", 21), ("1y", 252)):
        if len(close) > n:
            out[f"chg_{label}"] = float(close.iloc[-1] / close.iloc[-1 - n] - 1)
    return out
