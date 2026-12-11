import math

import pandas as pd
import pytest

from mosaic.analytics.backtest import event_study
from mosaic.analytics.signals import SIGNALS, find_events
from mosaic.models import DataKind


def prices(closes, start="2026-01-05"):
    days = pd.bdate_range(start=start, periods=len(closes)).strftime("%Y-%m-%d")
    return pd.DataFrame({"date": days, "close": closes, "volume": [1_000_000] * len(closes)})


def test_entry_is_the_first_close_after_the_event_and_excess_is_vs_benchmark():
    stock = prices([100, 100, 110, 121, 121, 121])
    bench = prices([100, 100, 100, 105, 105, 105])
    # Event on day 0 (2026-01-05). Entry at day 1's close (100). 2 days later: day 3 close 121.
    result = event_study(stock, bench, ["2026-01-05"], horizons=(2,))
    [ev] = result.events
    assert ev.entry_date == "2026-01-06"
    assert ev.returns[2] == pytest.approx(0.21)
    assert ev.excess[2] == pytest.approx(0.21 - 0.05)


def test_event_on_a_weekend_enters_on_the_next_trading_day_after_it():
    stock = prices([100, 101, 102, 103, 104, 105, 106], start="2026-01-05")  # Mon..Tue next week
    result = event_study(stock, stock, ["2026-01-10"], horizons=(1,))  # Saturday
    assert result.events[0].entry_date == "2026-01-12"  # Monday


def test_events_without_enough_future_data_are_dropped_from_that_horizon():
    stock = prices([100, 101, 102])
    result = event_study(stock, stock, ["2026-01-05"], horizons=(1, 5))
    stats = {s.horizon: s for s in result.stats}
    assert stats[1].n == 1 and stats[5].n == 0
    assert stats[5].hit_rate is None and stats[5].sharpe is None


def test_stats_hit_rate_sharpe_drawdown():
    # Four events, horizon 1. Benchmark flat, so excess == stock return.
    closes = [100, 100, 110, 110, 99, 99, 108.9, 108.9, 98.01]
    stock = prices(closes)
    bench = prices([100] * len(closes))
    dates = list(stock["date"].iloc[[0, 2, 4, 6]])  # entries at idx 1,3,5,7
    result = event_study(stock, bench, dates, horizons=(1,))
    [s] = result.stats
    excess = [0.10, -0.10, 0.10, -0.10]
    assert s.n == 4
    assert s.hit_rate == pytest.approx(0.5)
    assert s.avg_excess == pytest.approx(0.0)
    mean = sum(excess) / 4
    sd = math.sqrt(sum((x - mean) ** 2 for x in excess) / 3)
    assert s.sharpe == pytest.approx(mean / sd * math.sqrt(252))
    # Equity 1 -> 1.1 -> 0.99 -> 1.089 -> 0.9801; the peak stays 1.1, so the worst drop is 0.9801/1.1 - 1
    assert s.max_drawdown == pytest.approx(0.9801 / 1.1 - 1)


def test_small_sample_warning():
    stock = prices([100 + i for i in range(30)])
    result = event_study(stock, stock, ["2026-01-05"], horizons=(5,))
    assert any("Small sample" in w for w in result.warnings)


def test_no_events_gives_empty_stats_and_a_warning():
    stock = prices([100, 101, 102])
    result = event_study(stock, stock, [], horizons=(1,))
    assert result.stats[0].n == 0
    assert any("No events" in w for w in result.warnings)


# --- signals --------------------------------------------------------------------------------

def insider(rows):
    return pd.DataFrame(rows, columns=["filed", "transaction_date", "owner", "code"])


def test_insider_cluster_triggers_on_the_filing_date_of_the_third_buyer():
    df = insider([
        ("2026-03-02", "2026-02-27", "A", "P"),
        ("2026-03-10", "2026-03-06", "B", "P"),
        ("2026-03-20", "2026-03-18", "C", "P"),  # third distinct insider within 30 days
        ("2026-03-21", "2026-03-19", "C", "P"),  # same window: no second event
        ("2026-03-05", "2026-03-04", "D", "S"),  # sales never count
    ])
    events = find_events("insider_cluster", {DataKind.INSIDER: df}, min_insiders=3, window_days=30)
    assert events == ["2026-03-20"]


def test_insider_cluster_ignores_buys_spread_too_far_apart():
    df = insider([
        ("2026-01-01", "2026-01-01", "A", "P"),
        ("2026-02-15", "2026-02-15", "B", "P"),
        ("2026-04-01", "2026-04-01", "C", "P"),
    ])
    assert find_events("insider_cluster", {DataKind.INSIDER: df}, min_insiders=3, window_days=30) == []


def test_congress_buys_use_filed_date_not_trade_date():
    df = pd.DataFrame(
        [("2026-05-20", "2026-04-02", "X", "BUY"), ("2026-06-01", "2026-05-01", "Y", "SELL")],
        columns=["filed", "transaction_date", "politician", "type"],
    )
    assert find_events("congress_buys", {DataKind.CONGRESS: df}, min_politicians=1, window_days=30) == ["2026-05-20"]


def test_earnings_surprise_uses_report_date():
    df = pd.DataFrame(
        [("2025-12-31", "2026-01-28", 12.0), ("2026-03-31", "2026-04-29", 2.0), ("2026-06-30", "2026-07-29", None)],
        columns=["fiscal_end", "reported", "surprise_pct"],
    )
    assert find_events("earnings_surprise", {DataKind.EARNINGS: df}, min_surprise_pct=5) == ["2026-01-28"]


def test_volume_spike_compares_to_the_previous_20_days_only():
    vols = [1_000_000] * 25
    vols[22] = 3_500_000
    px = prices([100] * 25)
    px["volume"] = vols
    assert find_events("volume_spike", {DataKind.PRICES: px}, multiple=3) == [px["date"].iloc[22]]


def test_every_signal_declares_what_it_needs_and_its_defaults():
    for sig in SIGNALS.values():
        assert sig.needs and sig.name and sig.description
        for p in sig.params.values():
            assert p.min <= p.default <= p.max


def test_unknown_signal():
    with pytest.raises(KeyError):
        find_events("nope", {})
