"""The HTTP API the dashboard talks to. Read-only: nothing here can place a trade."""

from __future__ import annotations

import asyncio
import math
from contextlib import asynccontextmanager
from dataclasses import asdict

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from mosaic import __version__
from mosaic.analytics import summaries
from mosaic.analytics.backtest import DEFAULT_HORIZONS, event_study
from mosaic.analytics.earnings_quality import earnings_quality
from mosaic.analytics.signals import SIGNALS, find_events
from mosaic.cache import Cache
from mosaic.config import Settings
from mosaic.http import make_client
from mosaic.models import DataKind, NotFound, Result, SourceError, SourceUnavailable
from mosaic.registry import Registry
from mosaic.sources import build_sources
from mosaic.sources.edgar import EdgarSource, short_company_name
from mosaic.watchlist import load_watchlist

DISCLAIMER = "Research tool, not financial advice."
BENCHMARK = "SPY"
TICKER_PANELS = [DataKind.PRICES, DataKind.OPTIONS, DataKind.NEWS, DataKind.INSIDER, DataKind.CONGRESS,
                 DataKind.ODDS, DataKind.IMAGERY, DataKind.POSITIONS]


def records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> JSON-safe rows (NaN becomes null)."""
    if df is None or df.empty:
        return []
    out = df.astype(object).where(df.notna(), None).to_dict("records")
    for row in out:
        for k, v in row.items():
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                row[k] = None
    return out


def panel(kind: DataKind, *, status: str, result: Result | None = None, message: str = "",
          summary: dict | None = None, rows: list[dict] | None = None) -> dict:
    return {
        "kind": kind.value,
        "status": status,
        "source": result.source if result else None,
        "fetched_at": result.fetched_at.isoformat() if result else None,
        "cached": result.cached if result else False,
        "rows": rows if rows is not None else (records(result.data) if result else []),
        "summary": summary or {},
        "message": message,
    }


class BacktestRequest(BaseModel):
    symbol: str
    signal: str
    params: dict[str, float] = Field(default_factory=dict)
    start: str | None = None
    end: str | None = None
    horizons: list[int] = Field(default_factory=lambda: list(DEFAULT_HORIZONS))


class Mosaic:
    """Everything a request needs: settings, registry, setup status, watchlist."""

    def __init__(self, settings: Settings, registry: Registry, status: list[dict]):
        self.settings = settings
        self.registry = registry
        self.status = status

    def sites(self, symbol: str) -> list[dict]:
        sites = load_watchlist(self.settings.watchlist_path).get(symbol, [])
        return [asdict(s) for s in sites]

    def hint(self, kind: DataKind) -> str:
        hints = [s["hint"] for s in self.status if kind.value in s["provides"] and s["hint"] and s["hint"] != "MCP"]
        return hints[0] if hints else "No source provides this yet. See CONTRIBUTING.md to add one."

    async def company(self, symbol: str) -> str | None:
        edgar = next((s for s in self.registry.sources if isinstance(s, EdgarSource)), None)
        if edgar is None:
            return None
        try:
            _, title = await edgar.lookup(symbol)
            return title
        except Exception:
            return None

    async def get(self, kind: DataKind, symbol: str, *, shareable_only: bool = False, **params) -> dict:
        """Fetch one panel, turning every failure into a status the UI can show."""
        try:
            result = await self.registry.fetch(kind, symbol, shareable_only=shareable_only, **params)
        except SourceUnavailable:
            return panel(kind, status="needs_setup", message=self.hint(kind))
        except NotFound as exc:
            return panel(kind, status="not_found", message=str(exc))
        except SourceError as exc:
            return panel(kind, status="error", message="; ".join(f"{k}: {v}" for k, v in exc.errors.items()))
        return panel(kind, status="ok", result=result)


def summarize(panels: dict[str, dict]) -> None:
    """Attach the one-line summary each panel shows at its top."""
    prices = panels.get("prices", {})
    spot = prices.get("rows", [{}])[-1].get("close") if prices.get("rows") else None
    fns = {
        "prices": summaries.price_summary,
        "news": summaries.news_summary,
        "insider": summaries.insider_summary,
        "congress": summaries.congress_summary,
    }
    for kind, p in panels.items():
        if p["status"] != "ok" or not p["rows"]:
            continue
        df = pd.DataFrame(p["rows"])
        if kind == "options":
            p["summary"] = summaries.options_summary(df, spot)
        elif kind in fns:
            p["summary"] = fns[kind](df)


async def ticker_view(m: Mosaic, symbol: str) -> dict:
    symbol = symbol.upper()
    company = await m.company(symbol)
    sites = m.sites(symbol)
    short = short_company_name(company) if company else None

    async def imagery() -> dict:
        if not sites:
            return panel(DataKind.IMAGERY, status="needs_site",
                         message=f"Add a site for {symbol} to watchlist.toml to see satellite scenes.")
        s = sites[0]
        return await m.get(DataKind.IMAGERY, symbol, lat=s["lat"], lon=s["lon"])

    jobs = []
    for kind in TICKER_PANELS:
        if kind is DataKind.IMAGERY:
            jobs.append(imagery())
        elif kind is DataKind.ODDS:
            jobs.append(m.get(kind, symbol, company=short))
        else:
            jobs.append(m.get(kind, symbol))
    results = await asyncio.gather(*jobs)
    panels = {p["kind"]: p for p in results}
    if company is None and all(p["status"] in ("not_found", "needs_setup", "needs_site", "error") for p in results) \
            and any(p["status"] == "not_found" for p in results):
        raise HTTPException(404, f"Unknown ticker: {symbol}")
    summarize(panels)
    return {"symbol": symbol, "company": company, "sites": sites, "panels": panels, "disclaimer": DISCLAIMER}


async def earnings_view(m: Mosaic, symbol: str, *, shareable_only: bool = False) -> dict:
    symbol = symbol.upper()
    try:
        result = await m.registry.fetch(DataKind.FINANCIALS, symbol, shareable_only=shareable_only)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except SourceUnavailable as exc:
        raise HTTPException(503, m.hint(DataKind.FINANCIALS)) from exc
    except SourceError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {
        "symbol": symbol,
        "company": await m.company(symbol),
        "source": result.source,
        "fetched_at": result.fetched_at.isoformat(),
        "report": earnings_quality(result.data),
        "disclaimer": DISCLAIMER,
    }


async def backtest_view(m: Mosaic, req: BacktestRequest) -> dict:
    symbol = req.symbol.upper()
    spec = SIGNALS.get(req.signal)
    if spec is None:
        raise HTTPException(400, f"Unknown signal '{req.signal}'. Options: {', '.join(SIGNALS)}")
    params = {k: float(req.params.get(k, p.default)) for k, p in spec.params.items()}
    for k, p in spec.params.items():
        if not p.min <= params[k] <= p.max:
            raise HTTPException(400, f"{p.label} must be between {p.min:g} and {p.max:g}")
    horizons = tuple(sorted({h for h in req.horizons if 1 <= h <= 252})) or DEFAULT_HORIZONS

    needs = set(spec.needs) | {DataKind.PRICES}
    fetched: dict[DataKind, Result] = {}
    try:
        for kind in needs:
            fetched[kind] = await m.registry.fetch(kind, symbol)
        bench = await m.registry.fetch(DataKind.PRICES, BENCHMARK)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except SourceUnavailable as exc:
        raise HTTPException(503, m.hint(exc.kind)) from exc
    except SourceError as exc:
        raise HTTPException(502, str(exc)) from exc

    events = find_events(req.signal, {k: r.data for k, r in fetched.items()}, **params)
    if req.start:
        events = [e for e in events if e >= req.start]
    if req.end:
        events = [e for e in events if e <= req.end]
    result = event_study(fetched[DataKind.PRICES].data, bench.data, events, horizons)
    return {
        "symbol": symbol,
        "signal": spec.to_json(),
        "params": params,
        "benchmark": BENCHMARK,
        "start": req.start,
        "end": req.end,
        "sources": sorted({r.source for r in fetched.values()} | {bench.source}),
        **result.to_json(),
        "disclaimer": DISCLAIMER,
    }


def create_app(settings: Settings | None = None, registry: Registry | None = None,
               status: list[dict] | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        http = None
        if registry is None:
            http = make_client(settings.sec_user_agent)
            sources, src_status = build_sources(settings, http)
            reg = Registry(sources, Cache(settings.resolved_cache_path()))
            app.state.mosaic = Mosaic(settings, reg, src_status)
        else:
            app.state.mosaic = Mosaic(settings, registry, status or [])
        yield
        if http is not None:
            await http.aclose()

    app = FastAPI(title="Mosaic", version=__version__, description=DISCLAIMER, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    def m() -> Mosaic:
        return app.state.mosaic

    @app.get("/api/health")
    async def health():
        mos = m()
        return {"version": __version__, "mode": "sample" if settings.sample_data else "live",
                "sources": mos.status, "disclaimer": DISCLAIMER}

    @app.get("/api/ticker/{symbol}")
    async def ticker(symbol: str):
        return await ticker_view(m(), symbol)

    @app.get("/api/earnings/{symbol}")
    async def earnings(symbol: str):
        return await earnings_view(m(), symbol)

    @app.get("/api/signals")
    async def signals():
        return [s.to_json() for s in SIGNALS.values()]

    @app.post("/api/backtest")
    async def backtest(req: BacktestRequest):
        return await backtest_view(m(), req)

    return app


app = create_app()
