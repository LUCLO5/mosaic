import pandas as pd
import pytest

from mosaic.analytics.earnings_quality import earnings_quality
from mosaic.sources.edgar import parse_companyfacts
from tests.conftest import load

BASE = {
    "revenue": 1000.0, "cogs": 600.0, "sga": 150.0, "net_income": 100.0, "cfo": 120.0, "depreciation": 50.0,
    "receivables": 100.0, "current_assets": 400.0, "ppe": 300.0, "total_assets": 1000.0,
    "current_liabilities": 200.0, "long_term_debt": 300.0, "securities": 0.0,
}


def year(end, **overrides):
    row = {"fiscal_end": end, "fiscal_year": int(end[:4]), "cik": 1234, **BASE, **overrides}
    for f in BASE:
        row[f"{f}__tag"] = "Tag"
        row[f"{f}__accn"] = "0000001234-26-000001"
    return row


def checks_by_id(report):
    return {c["id"]: c for c in report["checks"]}


def test_steady_company_m_score_equals_hand_calculation():
    # Same numbers both years -> every index is 1 and TATA = (100 - 120) / 1000 = -0.02
    fin = pd.DataFrame([year("2024-12-31"), year("2025-12-31")])
    report = earnings_quality(fin)
    m = checks_by_id(report)["m_score"]
    expected = -4.84 + 0.920 + 0.528 + 0.404 + 0.892 + 0.115 - 0.172 + 4.679 * -0.02 - 0.327
    assert m["value"] == pytest.approx(expected)
    assert m["status"] == "ok"
    assert m["details"]["components"]["DSRI"] == 1.0


def test_receivables_outrunning_revenue_is_flagged():
    fin = pd.DataFrame([year("2024-12-31"), year("2025-12-31", revenue=1050.0, receivables=130.0)])
    c = checks_by_id(earnings_quality(fin))["receivables"]
    assert c["value"] == pytest.approx(0.30 - 0.05)
    assert c["status"] == "flag"


def test_profit_without_cash_flags_accruals_conversion_and_m_score():
    fin = pd.DataFrame([year("2024-12-31"), year("2025-12-31", net_income=200.0, cfo=40.0, receivables=160.0)])
    c = checks_by_id(earnings_quality(fin))
    assert c["accruals"]["value"] == pytest.approx(160 / 1000)
    assert c["accruals"]["status"] == "flag"
    assert c["cash_conversion"]["value"] == pytest.approx(0.2)
    assert c["cash_conversion"]["status"] == "flag"
    assert c["m_score"]["status"] == "flag"


def test_missing_optional_inputs_use_neutral_values_and_say_so():
    fin = pd.DataFrame([year("2024-12-31", sga=None), year("2025-12-31", sga=None, depreciation=None)])
    m = checks_by_id(earnings_quality(fin))["m_score"]
    assert m["status"] != "n/a"
    assert set(m["details"]["neutral"]) == {"SGAI", "DEPI"}
    assert "neutral" in m["explanation"]


def test_missing_core_inputs_give_n_a_not_a_crash():
    fin = pd.DataFrame([year("2024-12-31", receivables=None), year("2025-12-31")])
    m = checks_by_id(earnings_quality(fin))["m_score"]
    assert m["status"] == "n/a" and "Accounts receivable (2024-12-31)" in m["explanation"]


def test_loss_year_cash_conversion_is_not_meaningful():
    fin = pd.DataFrame([year("2024-12-31"), year("2025-12-31", net_income=-50.0, cfo=10.0)])
    c = checks_by_id(earnings_quality(fin))["cash_conversion"]
    assert c["value"] is None and c["status"] == "ok"


def test_single_year_runs_only_single_year_checks():
    report = earnings_quality(pd.DataFrame([year("2025-12-31")]))
    assert [c["id"] for c in report["checks"]] == ["accruals", "cash_conversion"]


def test_empty_financials():
    assert earnings_quality(pd.DataFrame())["checks"] == []


def test_inputs_link_to_the_filing():
    report = earnings_quality(pd.DataFrame([year("2024-12-31"), year("2025-12-31")]))
    inp = checks_by_id(report)["accruals"]["inputs"][0]
    assert inp["url"] == "https://www.sec.gov/Archives/edgar/data/1234/000000123426000001/0000001234-26-000001-index.htm"
    assert inp["tag"] == "Tag" and inp["label"] == "Net income"


def test_real_ibm_filings_produce_every_check():
    report = earnings_quality(parse_companyfacts(load("edgar_companyfacts_ibm.json")))
    assert report["fiscal_end"] == "2025-12-31"
    c = checks_by_id(report)
    assert set(c) == {"m_score", "accruals", "receivables", "cash_conversion"}
    assert all(x["status"] in {"ok", "watch", "flag"} for x in c.values())
    # FY2025: CFO 13.193B / NI 10.593B
    assert c["cash_conversion"]["value"] == pytest.approx(13.193 / 10.593, rel=1e-3)
    assert len(report["history"]) == 6
