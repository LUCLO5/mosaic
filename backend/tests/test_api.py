import pandas as pd
import pytest
from fastapi.testclient import TestClient

from mosaic.api import create_app
from mosaic.config import Settings
from mosaic.models import DataKind, NotFound
from mosaic.registry import Registry
from mosaic.sources.base import Source
from mosaic.sources.sample import SampleSource
from tests.conftest import FIXTURES


@pytest.fixture
def sample_settings(tmp_path):
    return Settings(_env_file=None, sample_data=True, watchlist_path=tmp_path / "w.toml",
                    mcp_sources_path=tmp_path / "m.toml", cache_path=tmp_path / "c.duckdb")


@pytest.fixture
def client(sample_settings):
    reg = Registry([SampleSource(sample_settings, None)])
    status = [{"name": "sample", "enabled": True, "provides": ["prices"], "hint": ""},
              {"name": "skyfi", "enabled": False, "provides": ["imagery"], "hint": "Add SKYFI_API_KEY"}]
    with TestClient(create_app(sample_settings, reg, status)) as c:
        yield c


def test_health_reports_mode_and_sources(client):
    body = client.get("/api/health").json()
    assert body["mode"] == "sample"
    assert body["disclaimer"] == "Research tool, not financial advice."


def test_ticker_page_has_every_panel_and_missing_sources_do_not_break_it(client):
    body = client.get("/api/ticker/acme").json()
    assert body["symbol"] == "ACME"
    panels = body["panels"]
    assert set(panels) == {"prices", "options", "news", "insider", "congress", "odds", "imagery", "positions"}
    assert panels["prices"]["status"] == "ok" and panels["prices"]["summary"]["last"] > 0
    assert panels["options"]["summary"]["atm_iv"] > 0
    assert panels["imagery"]["status"] == "needs_site"


def test_ticker_imagery_uses_the_watchlist_site(client, sample_settings):
    sample_settings.watchlist_path.write_text('[[site]]\nsymbol = "ACME"\nname = "Plant"\nlat = 30\nlon = -97\n')
    body = client.get("/api/ticker/ACME").json()
    assert body["sites"] == [{"symbol": "ACME", "name": "Plant", "lat": 30.0, "lon": -97.0}]
    # Sample data has no imagery source, so the panel asks for SkyFi setup
    assert body["panels"]["imagery"]["status"] == "needs_setup"
    assert "SKYFI" in body["panels"]["imagery"]["message"]


def test_earnings_report(client):
    body = client.get("/api/earnings/ACME").json()
    ids = [c["id"] for c in body["report"]["checks"]]
    assert ids == ["m_score", "accruals", "receivables", "cash_conversion"]


def test_signals_listed_with_params(client):
    body = client.get("/api/signals").json()
    assert {s["id"] for s in body} == {"insider_cluster", "congress_buys", "earnings_surprise", "volume_spike"}


def test_backtest_runs_on_sample_data(client):
    body = client.post("/api/backtest", json={"symbol": "ACME", "signal": "volume_spike"}).json()
    assert body["benchmark"] == "SPY"
    assert [s["horizon"] for s in body["stats"]] == [5, 20, 60]
    assert body["stats"][0]["n"] > 0
    assert all(e["entry_date"] > e["event_date"] for e in body["events"])


def test_backtest_date_range_filters_events(client):
    full = client.post("/api/backtest", json={"symbol": "ACME", "signal": "volume_spike"}).json()
    cut = full["events"][len(full["events"]) // 2]["event_date"]
    part = client.post("/api/backtest", json={"symbol": "ACME", "signal": "volume_spike", "start": cut}).json()
    assert all(e["event_date"] >= cut for e in part["events"])
    assert len(part["events"]) < len(full["events"])


def test_backtest_rejects_bad_input(client):
    assert client.post("/api/backtest", json={"symbol": "ACME", "signal": "nope"}).status_code == 400
    r = client.post("/api/backtest", json={"symbol": "ACME", "signal": "volume_spike", "params": {"multiple": 99}})
    assert r.status_code == 400 and "between" in r.json()["detail"]


def test_unknown_ticker_is_404(sample_settings):
    class Missing(Source):
        name = "missing"
        provides = frozenset(DataKind)

        async def fetch(self, kind, symbol, **params):
            raise NotFound(f"{symbol} not found")

    with TestClient(create_app(sample_settings, Registry([Missing(sample_settings, None)]), [])) as c:
        assert c.get("/api/ticker/ZZZZ").status_code == 404
        assert c.get("/api/earnings/ZZZZ").status_code == 404


def test_no_sources_means_needs_setup_not_500(sample_settings):
    with TestClient(create_app(sample_settings, Registry([]), [])) as c:
        body = c.get("/api/ticker/IBM").json()
        assert {p["status"] for p in body["panels"].values()} <= {"needs_setup", "needs_site"}
        assert c.get("/api/earnings/IBM").status_code == 503
