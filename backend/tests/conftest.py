import json
from pathlib import Path

import httpx
import pytest

from mosaic.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str):
    path = FIXTURES / name
    return json.loads(path.read_text()) if name.endswith(".json") else path.read_text()


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        alphavantage_api_key="test-key",
        skyfi_api_key="sky-key",
        alpaca_key_id="id",
        alpaca_secret_key="secret",
        sec_user_agent="Mosaic tests tests@example.com",
        cache_path=tmp_path / "cache.duckdb",
        watchlist_path=tmp_path / "watchlist.toml",
        mcp_sources_path=tmp_path / "mcp_sources.toml",
    )


@pytest.fixture
async def http():
    async with httpx.AsyncClient() as client:
        yield client
