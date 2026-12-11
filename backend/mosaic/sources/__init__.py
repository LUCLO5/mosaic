"""Built-in sources, in priority order. The first enabled provider of a kind wins (odds merge all)."""

from __future__ import annotations

import httpx

from mosaic.config import Settings
from mosaic.sources.alpaca import AlpacaSource
from mosaic.sources.alphavantage import AlphaVantageSource
from mosaic.sources.base import Source
from mosaic.sources.edgar import EdgarSource
from mosaic.sources.mcp_source import MCPToolSource, load_mcp_specs
from mosaic.sources.odds import KalshiSource, PolymarketSource
from mosaic.sources.sample import SampleSource
from mosaic.sources.skyfi import SkyFiSource

BUILTIN: list[type[Source]] = [
    SampleSource,  # only when MOSAIC_SAMPLE_DATA=true; then it answers first
    AlpacaSource,  # adjusted daily bars with long history, plus your positions
    AlphaVantageSource,
    EdgarSource,
    PolymarketSource,
    KalshiSource,
    SkyFiSource,
]


def build_sources(settings: Settings, http: httpx.AsyncClient) -> tuple[list[Source], list[dict]]:
    """Return (enabled sources, setup status for every built-in source)."""
    enabled: list[Source] = []
    status: list[dict] = []
    for cls in BUILTIN:
        on = cls.enabled(settings)
        status.append({"name": cls.name, "enabled": on, "provides": sorted(k.value for k in cls.provides),
                       "hint": "" if on else cls.setup_hint})
        if on:
            enabled.append(cls(settings, http))
    for spec in load_mcp_specs(settings.mcp_sources_path):
        enabled.append(MCPToolSource(settings, http, spec))
        status.append({"name": spec.name, "enabled": True, "provides": [spec.kind.value], "hint": "MCP"})
    return enabled, status
