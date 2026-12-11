import pandas as pd
import pytest

from mosaic.cache import Cache
from mosaic.config import Settings
from mosaic.models import DataKind, NotFound, SourceError, SourceUnavailable
from mosaic.registry import Registry
from mosaic.sources.base import Source


def make_source(name, kinds, *, fail=False, shareable=False, rows=None, not_found=False):
    calls = []

    class Fake(Source):
        provides = frozenset(kinds)

        async def fetch(self, kind, symbol, **params):
            calls.append((kind, symbol, params))
            if not_found:
                raise NotFound(symbol)
            if fail:
                raise RuntimeError(f"{name} is down")
            return pd.DataFrame(rows or [{"value": 1, "from": name}])

    Fake.name = name
    Fake.shareable = shareable
    src = Fake(Settings(), http=None)
    src.calls = calls
    return src


async def test_falls_back_to_next_provider_on_error():
    down = make_source("down", [DataKind.PRICES], fail=True)
    up = make_source("up", [DataKind.PRICES])
    result = await Registry([down, up]).fetch(DataKind.PRICES, "aapl")
    assert result.source == "up"
    assert down.calls and up.calls
    assert up.calls[0][1] == "AAPL"


async def test_no_provider_raises_unavailable():
    reg = Registry([make_source("a", [DataKind.NEWS])])
    with pytest.raises(SourceUnavailable):
        await reg.fetch(DataKind.PRICES, "AAPL")


async def test_all_failing_raises_source_error_with_messages():
    reg = Registry([make_source("x", [DataKind.PRICES], fail=True)])
    with pytest.raises(SourceError) as err:
        await reg.fetch(DataKind.PRICES, "AAPL")
    assert "x is down" in err.value.errors["x"]


async def test_not_found_is_not_swallowed():
    reg = Registry([make_source("x", [DataKind.PRICES], not_found=True), make_source("y", [DataKind.PRICES])])
    with pytest.raises(NotFound):
        await reg.fetch(DataKind.PRICES, "ZZZZ")


async def test_cache_hit_skips_second_fetch():
    src = make_source("a", [DataKind.PRICES], rows=[{"date": "2026-01-02", "close": 10.5}])
    reg = Registry([src], cache=Cache())
    first = await reg.fetch(DataKind.PRICES, "AAPL")
    second = await reg.fetch(DataKind.PRICES, "AAPL")
    assert len(src.calls) == 1
    assert second.cached and not first.cached
    assert second.data.to_dict("records") == [{"date": "2026-01-02", "close": 10.5}]


async def test_odds_merge_rows_from_every_provider():
    a = make_source("poly", [DataKind.ODDS], rows=[{"q": "a"}])
    b = make_source("kalshi", [DataKind.ODDS], rows=[{"q": "b"}])
    c = make_source("broken", [DataKind.ODDS], fail=True)
    result = await Registry([a, b, c]).fetch(DataKind.ODDS, "NVDA")
    assert sorted(result.data["q"]) == ["a", "b"]
    assert result.source == "poly, kalshi"


async def test_shareable_only_skips_restricted_sources():
    restricted = make_source("paid", [DataKind.FINANCIALS])
    public = make_source("edgar", [DataKind.FINANCIALS], shareable=True)
    result = await Registry([restricted, public]).fetch(DataKind.FINANCIALS, "IBM", shareable_only=True)
    assert result.source == "edgar"
    assert not restricted.calls
