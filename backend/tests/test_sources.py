"""Each source is tested against real responses captured from its API (see tests/fixtures)."""

import httpx
import pytest
import respx

from mosaic.models import DataKind, NotFound
from mosaic.sources.alpaca import AlpacaSource, parse_bars
from mosaic.sources.alphavantage import AlphaVantageSource
from mosaic.sources.edgar import EdgarSource, parse_companyfacts, parse_form4, short_company_name
from mosaic.sources.mcp_source import MCPSourceSpec, MCPToolSource, load_mcp_specs
from mosaic.sources.odds import KalshiSource, PolymarketSource, parse_kalshi, parse_polymarket
from mosaic.sources.sample import SampleSource, sample_prices
from mosaic.sources.skyfi import SkyFiSource, square_aoi
from mosaic.watchlist import load_watchlist
from tests.conftest import load

AV = "https://www.alphavantage.co/query"


# --- SEC EDGAR -------------------------------------------------------------------------------

def test_companyfacts_gives_one_row_per_fiscal_year_with_provenance():
    df = parse_companyfacts(load("edgar_companyfacts_ibm.json"))
    assert list(df["fiscal_end"]) == sorted(df["fiscal_end"])
    fy2025 = df[df["fiscal_end"] == "2025-12-31"].iloc[0]
    assert fy2025["revenue"] == pytest.approx(67_535_000_000)
    assert fy2025["net_income"] == pytest.approx(10_593_000_000)
    assert fy2025["revenue__tag"] == "Revenues"
    assert fy2025["revenue__accn"].startswith("0000051143-")
    # IBM moved PP&E to a combined tag in 2022; the fallback tag still finds it
    assert fy2025["ppe__tag"].startswith("PropertyPlantAndEquipmentAndFinanceLease")


def test_companyfacts_with_no_annual_data_is_empty():
    assert parse_companyfacts({"cik": 1, "facts": {}}).empty


def test_form4_reads_open_market_purchase():
    rows = parse_form4(load("edgar_form4_purchase.xml"))
    assert rows == [
        {
            "transaction_date": "2026-09-29", "owner": "Laguarta Ramon", "title": "Director", "code": "P",
            "acquired_disposed": "A", "shares": 1000.0, "price": 220.5, "value": 220500.0,
            "security": "Capital Stock",
        }
    ]


def test_form4_with_only_derivatives_has_no_stock_rows():
    assert parse_form4(load("edgar_form4_ibm.xml")) == []


@pytest.mark.parametrize(
    "title,expected",
    [("NVIDIA CORP", "Nvidia"), ("Apple Inc.", "Apple"), ("AT&T INC.", "AT&T"), ("Tesla, Inc.", "Tesla")],
)
def test_short_company_name(title, expected):
    assert short_company_name(title) == expected


@respx.mock
async def test_edgar_insider_fetch_uses_filing_date_and_links(settings, http):
    EdgarSource._tickers = None
    respx.get("https://www.sec.gov/files/company_tickers.json").respond(json=load("edgar_company_tickers.json"))
    respx.get("https://data.sec.gov/submissions/CIK0000051143.json").respond(json=load("edgar_submissions_ibm.json"))
    respx.get(url__regex=r"https://www\.sec\.gov/Archives/edgar/data/51143/.*/primarydocument\.xml").respond(
        text=load("edgar_form4_purchase.xml")
    )
    df = await EdgarSource(settings, http).fetch(DataKind.INSIDER, "IBM", limit=3)
    assert len(df) == 3
    assert set(df["code"]) == {"P"}
    assert df["filed"].iloc[0] == "2026-10-01"
    assert df["url"].iloc[0].startswith("https://www.sec.gov/Archives/edgar/data/51143/")
    # SEC requires the configured User-Agent
    assert respx.calls[0].request.headers["User-Agent"] == "Mosaic tests tests@example.com"


@respx.mock
async def test_edgar_unknown_ticker_is_not_found(settings, http):
    EdgarSource._tickers = None
    respx.get("https://www.sec.gov/files/company_tickers.json").respond(json=load("edgar_company_tickers.json"))
    with pytest.raises(NotFound):
        await EdgarSource(settings, http).fetch(DataKind.FINANCIALS, "ZZZZ")


# --- Alpha Vantage ---------------------------------------------------------------------------

@respx.mock
async def test_alpha_vantage_daily_prices(settings, http):
    respx.get(AV, params={"function": "TIME_SERIES_DAILY"}).respond(json=load("av_time_series_daily_ibm.json"))
    df = await AlphaVantageSource(settings, http).fetch(DataKind.PRICES, "IBM")
    assert list(df.columns) == ["date", "open", "high", "low", "close", "volume"]
    assert df["date"].is_monotonic_increasing
    assert df.iloc[-1]["date"] == "2026-12-10" and df.iloc[-1]["close"] == pytest.approx(278.38)


@respx.mock
async def test_alpha_vantage_falls_back_to_compact_history(settings, http):
    route = respx.get(AV, params={"function": "TIME_SERIES_DAILY"})
    route.side_effect = [
        httpx.Response(200, json={"Information": "outputsize=full is a premium feature"}),
        httpx.Response(200, json=load("av_time_series_daily_ibm.json")),
    ]
    df = await AlphaVantageSource(settings, http).fetch(DataKind.PRICES, "IBM")
    assert len(df) == 100


@respx.mock
async def test_alpha_vantage_unknown_symbol(settings, http):
    respx.get(AV).respond(json={"Error Message": "Invalid API call."})
    with pytest.raises(NotFound):
        await AlphaVantageSource(settings, http).fetch(DataKind.PRICES, "ZZZZ")


@respx.mock
async def test_alpha_vantage_news_uses_ticker_specific_sentiment(settings, http):
    respx.get(AV, params={"function": "NEWS_SENTIMENT"}).respond(json=load("av_news_sentiment_ibm.json"))
    df = await AlphaVantageSource(settings, http).fetch(DataKind.NEWS, "IBM")
    first = df.iloc[0]
    assert first["published"] == "2026-12-10T14:30:00"
    assert first["sentiment"] == pytest.approx(0.402) and first["label"] == "Bullish"


@respx.mock
async def test_alpha_vantage_options_earnings_congress(settings, http):
    respx.get(AV, params={"function": "HISTORICAL_OPTIONS"}).respond(json=load("av_historical_options_ibm.json"))
    respx.get(AV, params={"function": "EARNINGS"}).respond(json=load("av_earnings_ibm.json"))
    respx.get(AV, params={"function": "CONGRESS_TRADES"}).respond(json=load("av_congress_trades_nvda.json"))
    src = AlphaVantageSource(settings, http)
    options = await src.fetch(DataKind.OPTIONS, "IBM")
    assert {"call", "put"} >= set(options["type"]) and options["iv"].notna().all()
    earnings = await src.fetch(DataKind.EARNINGS, "IBM")
    last = earnings.iloc[-1]
    assert last["reported"] == "2026-10-21" and last["surprise_pct"] == pytest.approx(2.4306)
    congress = await src.fetch(DataKind.CONGRESS, "NVDA")
    assert list(congress["type"]) == ["BUY", "SELL"]
    assert congress.iloc[0]["filed"] == "2026-12-08"


def test_alpha_vantage_needs_a_key(settings):
    assert AlphaVantageSource.enabled(settings)
    assert not AlphaVantageSource.enabled(settings.model_copy(update={"alphavantage_api_key": ""}))


# --- Prediction markets ----------------------------------------------------------------------

def test_polymarket_keeps_open_markets_that_name_the_company():
    df = parse_polymarket(load("polymarket_search_nvidia.json"), ["Nvidia", "NVDA"])
    assert len(df) > 0
    assert df["question"].str.contains("NVIDIA|Nvidia|NVDA", case=False).all()
    assert df["yes_price"].between(0, 1).all()
    assert df["url"].str.startswith("https://polymarket.com/event/").all()


def test_kalshi_filters_events_by_company():
    df = parse_kalshi(load("kalshi_events.json")["events"], ["Nvidia"])
    assert len(df) >= 1
    assert df["question"].str.contains("NVIDIA", case=False).all()
    assert parse_kalshi(load("kalshi_events.json")["events"], ["Zzyzx"]).empty


@respx.mock
async def test_odds_sources_query_by_company_name(settings, http):
    KalshiSource._events = []
    poly = respx.get("https://gamma-api.polymarket.com/public-search").respond(
        json=load("polymarket_search_nvidia.json")
    )
    respx.get("https://api.elections.kalshi.com/trade-api/v2/events").respond(json=load("kalshi_events.json"))
    p = await PolymarketSource(settings, http).fetch(DataKind.ODDS, "NVDA", company="Nvidia")
    k = await KalshiSource(settings, http).fetch(DataKind.ODDS, "NVDA", company="Nvidia")
    assert poly.calls[0].request.url.params["q"] == "Nvidia"
    assert len(p) and len(k)


# --- SkyFi -----------------------------------------------------------------------------------

def test_square_aoi_is_closed_and_centred():
    wkt = square_aoi(30.0, -97.0, side_km=2)
    pts = wkt.removeprefix("POLYGON((").removesuffix("))").split(",")
    assert pts[0] == pts[-1] and len(pts) == 5
    xs = [float(p.split()[0]) for p in pts]
    assert sum(xs[:4]) / 4 == pytest.approx(-97.0)


@respx.mock
async def test_skyfi_archive_search(settings, http):
    route = respx.post("https://app.skyfi.com/platform-api/archives").respond(json=load("skyfi_archives.json"))
    df = await SkyFiSource(settings, http).fetch(DataKind.IMAGERY, "TSLA", lat=30.22, lon=-97.62)
    assert list(df["archive_id"]) == ["a2", "a1"]  # newest first
    assert df.iloc[1]["thumbnail"] == "https://example.com/t1.png"
    req = route.calls[0].request
    assert req.headers["X-Skyfi-Api-Key"] == "sky-key"
    assert b"POLYGON" in req.content


# --- Alpaca ----------------------------------------------------------------------------------

@respx.mock
async def test_alpaca_positions_are_read_only_and_filtered(settings, http):
    route = respx.get("https://paper-api.alpaca.markets/v2/positions").respond(
        json=[
            {"symbol": "AAPL", "qty": "3", "side": "long", "avg_entry_price": "150", "current_price": "180",
             "market_value": "540", "cost_basis": "450", "unrealized_pl": "90", "unrealized_plpc": "0.2"},
            {"symbol": "MSFT", "qty": "1", "side": "long", "avg_entry_price": "300", "current_price": "310",
             "market_value": "310", "cost_basis": "300", "unrealized_pl": "10", "unrealized_plpc": "0.033"},
        ]
    )
    df = await AlpacaSource(settings, http).fetch(DataKind.POSITIONS, "AAPL")
    assert df.to_dict("records")[0]["unrealized_pl"] == 90.0 and len(df) == 1
    assert route.calls[0].request.method == "GET"


def test_alpaca_bars():
    df = parse_bars([{"t": "2026-01-02T05:00:00Z", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 100}])
    assert df.to_dict("records") == [{"date": "2026-01-02", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 100}]


# --- MCP -------------------------------------------------------------------------------------

async def test_mcp_tool_source_maps_rows_and_filters_symbol(settings):
    calls = []

    async def fake_call(tool, args):
        calls.append((tool, args))
        return {"data": {"positions": [
            {"ticker": "AAPL", "quantity": 2, "average_buy_price": 100},
            {"ticker": "TSLA", "quantity": 1, "average_buy_price": 200},
        ]}}

    spec = MCPSourceSpec(
        name="robinhood", kind=DataKind.POSITIONS, tool="get_positions", url="https://example.com/mcp",
        args={"filter": "{symbol}"}, rows_path="data.positions", symbol_field="ticker",
        columns={"ticker": "symbol", "quantity": "qty", "average_buy_price": "avg_entry"},
    )
    src = MCPToolSource(settings, None, spec, call_tool=fake_call)
    df = await src.fetch(DataKind.POSITIONS, "AAPL")
    assert calls == [("get_positions", {"filter": "AAPL"})]
    assert df.to_dict("records") == [{"symbol": "AAPL", "qty": 2, "avg_entry": 100}]
    assert src.name == "robinhood" and src.provides == frozenset({DataKind.POSITIONS})


def test_mcp_specs_load_from_toml(tmp_path):
    path = tmp_path / "mcp_sources.toml"
    path.write_text('[[source]]\nname = "x"\nkind = "news"\ntool = "t"\ncommand = ["npx", "srv"]\n')
    [spec] = load_mcp_specs(path)
    assert spec.kind is DataKind.NEWS and spec.command == ["npx", "srv"]
    path.write_text('[[source]]\nname = "x"\nkind = "news"\ntool = "t"\n')
    with pytest.raises(ValueError):
        load_mcp_specs(path)


# --- Watchlist and sample data ---------------------------------------------------------------

def test_watchlist(tmp_path):
    path = tmp_path / "w.toml"
    path.write_text('[[site]]\nsymbol = "tsla"\nname = "Giga Texas"\nlat = 30.22\nlon = -97.62\n')
    assert load_watchlist(path)["TSLA"][0].name == "Giga Texas"
    assert load_watchlist(tmp_path / "missing.toml") == {}
    path.write_text('[[site]]\nsymbol = "X"\nlat = 120\nlon = 0\n')
    with pytest.raises(ValueError):
        load_watchlist(path)


async def test_sample_source_is_deterministic_and_covers_kinds(settings):
    on = settings.model_copy(update={"sample_data": True})
    assert SampleSource.enabled(on) and not SampleSource.enabled(settings)
    src = SampleSource(on, None)
    for kind in SampleSource.provides:
        assert len(await src.fetch(kind, "ACME", company="Acme")) > 0, kind
    assert sample_prices("ACME").equals(sample_prices("ACME"))
    assert not sample_prices("ACME")["close"].equals(sample_prices("BETA")["close"])
