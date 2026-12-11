"""Settings come from environment variables or a local `.env` file. Keys never leave your machine."""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Market data
    alphavantage_api_key: str = ""
    # SEC asks every client to identify itself: "Your Name your@email.com"
    sec_user_agent: str = "Mosaic research terminal (set SEC_USER_AGENT) contact@example.com"
    # Satellite imagery
    skyfi_api_key: str = ""
    # Broker (read-only: positions and bars)
    alpaca_key_id: str = ""
    alpaca_secret_key: str = ""
    alpaca_paper: bool = True
    # Prediction markets are public; turn them off if you like
    enable_polymarket: bool = True
    enable_kalshi: bool = True

    # Synthetic data for trying Mosaic without any keys. Clearly labeled in the UI.
    sample_data: bool = Field(False, validation_alias=AliasChoices("MOSAIC_SAMPLE_DATA", "SAMPLE_DATA", "sample_data"))

    # Files
    cache_path: Path = Path("~/.mosaic/cache.duckdb")
    watchlist_path: Path = Path("watchlist.toml")
    mcp_sources_path: Path = Path("mcp_sources.toml")

    # Default cache lifetime in seconds (per-kind overrides live in registry.DEFAULT_TTL)
    cache_ttl: int = 900

    # CORS origins allowed to call the API (the Vite dev server by default)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    def resolved_cache_path(self) -> Path:
        return self.cache_path.expanduser()
