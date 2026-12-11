"""SEC EDGAR: annual financials (XBRL company facts) and insider trades (Form 4).

EDGAR data is public domain, so this source is `shareable` and feeds the public demo.
SEC requires a descriptive User-Agent and at most 10 requests per second.
"""

from __future__ import annotations

import asyncio
import re
import xml.etree.ElementTree as ET
from datetime import date

import pandas as pd

from mosaic.http import request
from mosaic.models import DataKind, NotFound
from mosaic.sources.base import Source

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"

# Field -> XBRL tags to try in order. Flows are annual durations; the rest are year-end balances.
FLOW_TAGS: dict[str, list[str]] = {
    "revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
    ],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "cfo": [
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ],
    "depreciation": [
        "DepreciationDepletionAndAmortization",
        "DepreciationAndAmortization",
        "DepreciationAmortizationAndAccretionNet",
        "Depreciation",
    ],
}
INSTANT_TAGS: dict[str, list[str]] = {
    "receivables": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"],
    "current_assets": ["AssetsCurrent"],
    "ppe": [
        "PropertyPlantAndEquipmentNet",
        "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization",
    ],
    "total_assets": ["Assets"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "securities": [
        "MarketableSecuritiesCurrent",
        "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
        "ShortTermInvestments",
    ],
}
FIELDS = list(FLOW_TAGS) + list(INSTANT_TAGS)
ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "40-F"}


def filing_url(cik: int | str, accession: str) -> str:
    """Link to a filing's index page on EDGAR."""
    acc = accession.replace("-", "")
    return ARCHIVE_URL.format(cik=int(cik), acc=acc, doc=f"{accession}-index.htm")


def _annual_points(facts: dict, tag: str, *, flow: bool) -> dict[str, dict]:
    """Map fiscal-year-end date -> the latest-filed annual value for one tag."""
    units = facts.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {})
    points: dict[str, dict] = {}
    for p in units.get("USD", []):
        if p.get("form") not in ANNUAL_FORMS:
            continue
        end = p.get("end")
        if not end:
            continue
        if flow:
            start = p.get("start")
            if not start:
                continue
            days = (date.fromisoformat(end) - date.fromisoformat(start)).days
            if not 330 <= days <= 400:
                continue
        prev = points.get(end)
        if prev is None or p.get("filed", "") > prev.get("filed", ""):
            points[end] = p
    return points


def parse_companyfacts(facts: dict, years: int = 6) -> pd.DataFrame:
    """One row per fiscal year (newest last). For each field: value, XBRL tag, accession, filing date."""
    by_field: dict[str, list[tuple[str, dict[str, dict]]]] = {}
    for field, tags in {**FLOW_TAGS, **INSTANT_TAGS}.items():
        flow = field in FLOW_TAGS
        by_field[field] = [(tag, _annual_points(facts, tag, flow=flow)) for tag in tags]

    # Fiscal years are the period ends that report revenue or net income.
    ends: set[str] = set()
    for field in ("revenue", "net_income"):
        for _, pts in by_field[field]:
            ends.update(pts)
    if not ends:
        return pd.DataFrame()
    ends_sorted = sorted(ends)[-years:]

    cik = facts.get("cik")
    rows = []
    for end in ends_sorted:
        row: dict = {"fiscal_end": end, "fiscal_year": int(end[:4]), "cik": cik}
        for field in FIELDS:
            row[field] = None
            row[f"{field}__tag"] = None
            row[f"{field}__accn"] = None
            row[f"{field}__filed"] = None
            for tag, pts in by_field[field]:
                p = pts.get(end)
                if p is not None:
                    row[field] = float(p["val"])
                    row[f"{field}__tag"] = tag
                    row[f"{field}__accn"] = p.get("accn")
                    row[f"{field}__filed"] = p.get("filed")
                    break
        rows.append(row)
    return pd.DataFrame(rows)


def _text(el: ET.Element | None, path: str) -> str | None:
    if el is None:
        return None
    found = el.find(path)
    if found is None or found.text is None:
        return None
    return found.text.strip() or None


def parse_form4(xml: str) -> list[dict]:
    """Non-derivative transactions from one Form 4: who, what code, how many shares, at what price."""
    root = ET.fromstring(xml)
    owner = root.find("reportingOwner")
    name = _text(owner, "reportingOwnerId/rptOwnerName") or "Unknown"
    rel = owner.find("reportingOwnerRelationship") if owner is not None else None
    title = _text(rel, "officerTitle")
    if not title and _text(rel, "isDirector") in ("1", "true"):
        title = "Director"
    if not title and _text(rel, "isTenPercentOwner") in ("1", "true"):
        title = "10% owner"
    rows = []
    for tx in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        shares = _text(tx, "transactionAmounts/transactionShares/value")
        price = _text(tx, "transactionAmounts/transactionPricePerShare/value")
        shares_f = float(shares) if shares else None
        price_f = float(price) if price else None
        rows.append(
            {
                "transaction_date": _text(tx, "transactionDate/value"),
                "owner": name,
                "title": title or "",
                "code": _text(tx, "transactionCoding/transactionCode"),
                "acquired_disposed": _text(tx, "transactionAmounts/transactionAcquiredDisposedCode/value"),
                "shares": shares_f,
                "price": price_f,
                "value": shares_f * price_f if shares_f is not None and price_f is not None else None,
                "security": _text(tx, "securityTitle/value"),
            }
        )
    return rows


class EdgarSource(Source):
    name = "sec_edgar"
    provides = frozenset({DataKind.FINANCIALS, DataKind.INSIDER})
    shareable = True
    setup_hint = "Set SEC_USER_AGENT to 'Your Name your@email.com' (SEC requires it)."

    _tickers: dict[str, tuple[int, str]] | None = None

    def __init__(self, settings, http):
        super().__init__(settings, http)
        self._sem = asyncio.Semaphore(5)

    async def _get(self, url: str):
        async with self._sem:
            return await request(self.http, "GET", url, headers={"User-Agent": self.settings.sec_user_agent})

    async def lookup(self, symbol: str) -> tuple[int, str]:
        """Return (CIK, company name) for a ticker."""
        if EdgarSource._tickers is None:
            data = (await self._get(TICKERS_URL)).json()
            EdgarSource._tickers = {
                v["ticker"].upper(): (int(v["cik_str"]), v["title"]) for v in data.values()
            }
        hit = EdgarSource._tickers.get(symbol.upper().replace(".", "-"))
        if hit is None:
            raise NotFound(f"{symbol} is not an SEC-registered ticker")
        return hit

    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        cik, _ = await self.lookup(symbol)
        if kind is DataKind.FINANCIALS:
            facts = (await self._get(FACTS_URL.format(cik=cik))).json()
            return parse_companyfacts(facts, years=int(params.get("years", 6)))
        if kind is DataKind.INSIDER:
            return await self._insider(cik, limit=int(params.get("limit", 40)))
        raise ValueError(kind)

    async def _insider(self, cik: int, limit: int) -> pd.DataFrame:
        sub = (await self._get(SUBMISSIONS_URL.format(cik=cik))).json()
        recent = sub["filings"]["recent"]
        filings = [
            (recent["accessionNumber"][i], recent["filingDate"][i], recent["primaryDocument"][i])
            for i, form in enumerate(recent["form"])
            if form == "4"
        ][:limit]

        async def one(acc: str, filed: str, doc: str) -> list[dict]:
            raw_doc = doc.rsplit("/", 1)[-1]  # strip the xsl rendering prefix to get raw XML
            url = ARCHIVE_URL.format(cik=cik, acc=acc.replace("-", ""), doc=raw_doc)
            try:
                xml = (await self._get(url)).text
                rows = parse_form4(xml)
            except Exception:
                return []
            for r in rows:
                r.update({"filed": filed, "accession": acc, "url": filing_url(cik, acc)})
            return rows

        batches = await asyncio.gather(*(one(*f) for f in filings))
        rows = [r for batch in batches for r in batch]
        cols = ["filed", "transaction_date", "owner", "title", "code", "acquired_disposed",
                "shares", "price", "value", "security", "accession", "url"]
        df = pd.DataFrame(rows, columns=cols)
        return df.sort_values(["filed", "transaction_date"], ascending=False, ignore_index=True)


_SUFFIX = re.compile(
    r"\b(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|holdings?|group|sa|nv|ag|"
    r"class [a-z]|the|/[a-z]{2}/?)\b\.?",
    re.IGNORECASE,
)


def short_company_name(title: str) -> str:
    """'NVIDIA CORP' -> 'Nvidia'; 'Apple Inc.' -> 'Apple'. Used to search prediction markets."""
    name = _SUFFIX.sub("", title.replace(",", " "))
    name = re.sub(r"[^A-Za-z0-9 .&'-]", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .-")
    if not (name.isupper() or name.islower()):
        return name
    # Shouting names get title case, but short words like "AT&T" or "3M" stay as they are.
    return " ".join(w if len(w) <= 4 and w.isupper() else w.capitalize() for w in name.split())
