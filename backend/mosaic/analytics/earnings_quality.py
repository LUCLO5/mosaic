"""Earnings quality: does reported profit look like it is backed by cash and honest accounting?

Four checks, each traceable to the XBRL tag and filing it came from:

- Beneish M-score (Beneish 1999, 8-variable model). Above -1.78 resembles past manipulators.
- Accruals ratio (Sloan 1996, cash-flow form): (net income - operating cash flow) / average assets.
- Receivables vs revenue: receivables growing much faster than sales can mean aggressive booking.
- Cash conversion: operating cash flow / net income.

These are screens, not verdicts. A flag is a reason to read the filing, not a conclusion.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import pandas as pd

from mosaic.sources.edgar import filing_url

LABELS = {
    "revenue": "Revenue",
    "cogs": "Cost of revenue",
    "sga": "SG&A expense",
    "net_income": "Net income",
    "cfo": "Operating cash flow",
    "depreciation": "Depreciation",
    "receivables": "Accounts receivable",
    "current_assets": "Current assets",
    "ppe": "PP&E, net",
    "total_assets": "Total assets",
    "current_liabilities": "Current liabilities",
    "long_term_debt": "Long-term debt",
    "securities": "Short-term securities",
}

M_FLAG, M_WATCH = -1.78, -2.22


@dataclass
class Input:
    field: str
    label: str
    fiscal_end: str
    value: float | None
    tag: str | None
    url: str | None


@dataclass
class Check:
    id: str
    name: str
    status: str  # ok | watch | flag | n/a
    value: float | None
    display: str
    threshold: str
    explanation: str
    inputs: list[Input] = field(default_factory=list)
    details: dict = field(default_factory=dict)


def _val(row: pd.Series, f: str) -> float | None:
    v = row.get(f)
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return float(v)


def _input(row: pd.Series, f: str) -> Input:
    cik, accn = row.get("cik"), row.get(f"{f}__accn")
    has_link = cik is not None and not pd.isna(cik) and isinstance(accn, str) and accn
    tag = row.get(f"{f}__tag")
    return Input(
        field=f,
        label=LABELS.get(f, f),
        fiscal_end=str(row["fiscal_end"]),
        value=_val(row, f),
        tag=tag if isinstance(tag, str) else None,
        url=filing_url(int(cik), accn) if has_link else None,
    )


def _missing(rows: list[pd.Series], fields: list[str]) -> list[str]:
    return [f"{LABELS[f]} ({r['fiscal_end']})" for r in rows for f in fields if _val(r, f) is None]


def beneish(cur: pd.Series, prev: pd.Series) -> Check:
    core = ["revenue", "cogs", "receivables", "current_assets", "total_assets", "net_income", "cfo"]
    missing = _missing([cur, prev], core)
    inputs = [_input(r, f) for r in (prev, cur) for f in core + ["ppe", "securities", "depreciation", "sga",
                                                                 "current_liabilities", "long_term_debt"]]
    name, threshold = "Beneish M-score", f"Flag above {M_FLAG}; watch above {M_WATCH}"
    explanation = ("Eight ratios that rose in companies later caught manipulating earnings: receivables, "
                   "margins, asset quality, growth, depreciation, overhead, accruals and leverage.")
    if missing:
        return Check("m_score", name, "n/a", None, "n/a", threshold,
                     f"Not enough data: missing {', '.join(missing)}.", inputs)

    g = lambda r, f: _val(r, f)  # noqa: E731
    neutral: list[str] = []

    def ratio(num, den, label):
        if num is None or den in (None, 0):
            neutral.append(label)
            return 1.0
        return num / den

    s1, s0 = g(cur, "revenue"), g(prev, "revenue")
    dsri = (g(cur, "receivables") / s1) / (g(prev, "receivables") / s0)
    gm1, gm0 = (s1 - g(cur, "cogs")) / s1, (s0 - g(prev, "cogs")) / s0
    gmi = ratio(gm0, gm1, "GMI")
    ppe1, ppe0 = g(cur, "ppe"), g(prev, "ppe")
    sec1, sec0 = g(cur, "securities") or 0.0, g(prev, "securities") or 0.0
    if ppe1 is None or ppe0 is None:
        aqi = ratio(None, None, "AQI")
    else:
        aq1 = 1 - (g(cur, "current_assets") + ppe1 + sec1) / g(cur, "total_assets")
        aq0 = 1 - (g(prev, "current_assets") + ppe0 + sec0) / g(prev, "total_assets")
        aqi = ratio(aq1, aq0, "AQI")
    sgi = s1 / s0
    d1, d0 = g(cur, "depreciation"), g(prev, "depreciation")
    if None in (d1, d0, ppe1, ppe0):
        depi = ratio(None, None, "DEPI")
    else:
        depi = ratio(d0 / (d0 + ppe0), d1 / (d1 + ppe1), "DEPI")
    sga1, sga0 = g(cur, "sga"), g(prev, "sga")
    sgai = ratio(sga1 / s1, sga0 / s0, "SGAI") if sga1 is not None and sga0 is not None else ratio(None, None, "SGAI")
    cl1, cl0 = g(cur, "current_liabilities"), g(prev, "current_liabilities")
    if cl1 is None or cl0 is None:
        lvgi = ratio(None, None, "LVGI")
    else:
        lev1 = (cl1 + (g(cur, "long_term_debt") or 0)) / g(cur, "total_assets")
        lev0 = (cl0 + (g(prev, "long_term_debt") or 0)) / g(prev, "total_assets")
        lvgi = ratio(lev1, lev0, "LVGI")
    tata = (g(cur, "net_income") - g(cur, "cfo")) / g(cur, "total_assets")

    m = (-4.84 + 0.920 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi
         - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi)
    status = "flag" if m > M_FLAG else "watch" if m > M_WATCH else "ok"
    if neutral:
        explanation += f" Set to neutral (1.0) for missing data: {', '.join(neutral)}."
    components = {"DSRI": dsri, "GMI": gmi, "AQI": aqi, "SGI": sgi, "DEPI": depi, "SGAI": sgai,
                  "TATA": tata, "LVGI": lvgi}
    return Check("m_score", name, status, m, f"{m:.2f}", threshold, explanation, inputs,
                 {"components": {k: round(v, 4) for k, v in components.items()}, "neutral": neutral})


def accruals(cur: pd.Series, prev: pd.Series | None) -> Check:
    fields = ["net_income", "cfo", "total_assets"]
    rows = [cur] + ([prev] if prev is not None else [])
    inputs = [_input(cur, f) for f in fields] + ([_input(prev, "total_assets")] if prev is not None else [])
    name, threshold = "Accruals ratio", "Flag above 10%; watch above 5%"
    explanation = ("Profit not yet backed by cash, as a share of assets. High accruals have historically "
                   "predicted weaker future earnings and returns.")
    missing = _missing([cur], fields)
    if missing:
        return Check("accruals", name, "n/a", None, "n/a", threshold, f"Missing {', '.join(missing)}.", inputs)
    assets = [_val(r, "total_assets") for r in rows if _val(r, "total_assets") is not None]
    avg_assets = sum(assets) / len(assets)
    value = (_val(cur, "net_income") - _val(cur, "cfo")) / avg_assets
    status = "flag" if value > 0.10 else "watch" if value > 0.05 else "ok"
    return Check("accruals", name, status, value, f"{value:.1%}", threshold, explanation, inputs)


def receivables_vs_revenue(cur: pd.Series, prev: pd.Series) -> Check:
    fields = ["receivables", "revenue"]
    inputs = [_input(r, f) for r in (prev, cur) for f in fields]
    name, threshold = "Receivables vs revenue", "Flag above 10 points; watch above 5"
    explanation = ("How much faster receivables grew than revenue. Sales booked but not collected can "
                   "signal channel stuffing or loose credit terms.")
    missing = _missing([cur, prev], fields)
    if missing or _val(prev, "receivables") == 0 or _val(prev, "revenue") == 0:
        return Check("receivables", name, "n/a", None, "n/a", threshold,
                     f"Missing {', '.join(missing) or 'a non-zero prior year'}.", inputs)
    ar_g = _val(cur, "receivables") / _val(prev, "receivables") - 1
    rev_g = _val(cur, "revenue") / _val(prev, "revenue") - 1
    gap = ar_g - rev_g
    status = "flag" if gap > 0.10 else "watch" if gap > 0.05 else "ok"
    return Check("receivables", name, status, gap, f"{gap * 100:+.1f} pts", threshold, explanation, inputs,
                 {"receivables_growth": ar_g, "revenue_growth": rev_g})


def cash_conversion(cur: pd.Series) -> Check:
    fields = ["cfo", "net_income"]
    inputs = [_input(cur, f) for f in fields]
    name, threshold = "Cash conversion", "Flag below 0.8x; watch below 1.0x"
    explanation = "Operating cash flow for each dollar of net income. Healthy businesses usually convert at or above 1x."
    missing = _missing([cur], fields)
    if missing:
        return Check("cash_conversion", name, "n/a", None, "n/a", threshold, f"Missing {', '.join(missing)}.", inputs)
    ni, cfo = _val(cur, "net_income"), _val(cur, "cfo")
    if ni <= 0:
        status = "ok" if cfo > 0 else "watch"
        return Check("cash_conversion", name, status, None, "n/a (loss year)", threshold,
                     explanation + " Not meaningful in a loss year; compare cash flow to the loss directly.", inputs)
    value = cfo / ni
    status = "flag" if value < 0.8 else "watch" if value < 1.0 else "ok"
    return Check("cash_conversion", name, status, value, f"{value:.2f}x", threshold, explanation, inputs)


def earnings_quality(fin: pd.DataFrame) -> dict:
    """Run every check on the latest fiscal year, plus a per-year history."""
    if fin is None or fin.empty:
        return {"fiscal_end": None, "prior_fiscal_end": None, "checks": [], "history": [],
                "note": "No annual financial statements found."}
    fin = fin.sort_values("fiscal_end").reset_index(drop=True)
    cur = fin.iloc[-1]
    prev = fin.iloc[-2] if len(fin) > 1 else None
    checks: list[Check] = [accruals(cur, prev), cash_conversion(cur)]
    if prev is not None:
        checks.insert(0, beneish(cur, prev))
        checks.insert(2, receivables_vs_revenue(cur, prev))

    history = []
    for i in range(len(fin)):
        row, before = fin.iloc[i], fin.iloc[i - 1] if i else None
        entry = {"fiscal_end": str(row["fiscal_end"]),
                 "revenue": _val(row, "revenue"), "net_income": _val(row, "net_income"), "cfo": _val(row, "cfo"),
                 "accruals_ratio": accruals(row, before).value,
                 "cash_conversion": cash_conversion(row).value,
                 "m_score": beneish(row, before).value if before is not None else None}
        history.append(entry)

    return {
        "fiscal_end": str(cur["fiscal_end"]),
        "prior_fiscal_end": str(prev["fiscal_end"]) if prev is not None else None,
        "checks": [asdict(c) for c in checks],
        "history": history,
        "note": "Screens, not verdicts. A flag is a reason to read the filing.",
    }
