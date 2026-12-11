"""Write the static JSON the GitHub Pages demo reads.

Only shareable sources (SEC EDGAR, public domain) are published as rows. Back-test results are
Mosaic's own computed statistics; the prices behind them are never written out.

    python -m mosaic.export_demo --symbols IBM,MSFT,NVDA --out ../frontend/public/data
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

from mosaic.api import (DISCLAIMER, TICKER_PANELS, BacktestRequest, Mosaic, backtest_view, earnings_view,
                        panel, summarize)
from mosaic.analytics.signals import SIGNALS
from mosaic.cache import Cache
from mosaic.config import Settings
from mosaic.http import make_client
from mosaic.models import DataKind
from mosaic.registry import Registry
from mosaic.sources import build_sources

log = logging.getLogger("mosaic.export")
DEMO_PANELS = {DataKind.INSIDER}


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":"), default=str))


async def export(symbols: list[str], out: Path, settings: Settings) -> dict:
    http = make_client(settings.sec_user_agent)
    sources, status = build_sources(settings, http)
    m = Mosaic(settings, Registry(sources, Cache(settings.resolved_cache_path())), status)
    index = {"generated_at": datetime.now(timezone.utc).isoformat(), "mode": "demo",
             "sample": settings.sample_data, "symbols": [], "disclaimer": DISCLAIMER}
    _write(out / "signals.json", [s.to_json() for s in SIGNALS.values()])
    try:
        for symbol in [s.strip().upper() for s in symbols if s.strip()]:
            company = await m.company(symbol)
            shareable = not settings.sample_data
            panels = {}
            for kind in TICKER_PANELS:
                if kind in DEMO_PANELS:
                    panels[kind.value] = await m.get(kind, symbol, shareable_only=shareable)
                else:
                    panels[kind.value] = panel(kind, status="live_only",
                                               message="Run Mosaic locally with your own keys to see this panel.")
            summarize(panels)
            _write(out / symbol / "ticker.json", {"symbol": symbol, "company": company, "sites": [],
                                                  "panels": panels, "disclaimer": DISCLAIMER})
            try:
                _write(out / symbol / "earnings.json", await earnings_view(m, symbol, shareable_only=shareable))
            except HTTPException as exc:
                log.warning("earnings for %s: %s", symbol, exc.detail)
            backtests = []
            for sig in SIGNALS:
                try:
                    result = await backtest_view(m, BacktestRequest(symbol=symbol, signal=sig))
                except HTTPException as exc:
                    log.info("back-test %s %s skipped: %s", symbol, sig, exc.detail)
                    continue
                _write(out / symbol / "backtest" / f"{sig}.json", result)
                backtests.append(sig)
            index["symbols"].append({"symbol": symbol, "company": company, "backtests": backtests})
            log.info("exported %s (%d back-tests)", symbol, len(backtests))
    finally:
        await http.aclose()
    _write(out / "index.json", index)
    return index


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--symbols", default="AAPL,MSFT,NVDA,IBM,TSLA")
    parser.add_argument("--out", type=Path, default=Path("../frontend/public/data"))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    index = asyncio.run(export(args.symbols.split(","), args.out, Settings()))
    print(json.dumps(index, indent=2))


if __name__ == "__main__":
    main()
