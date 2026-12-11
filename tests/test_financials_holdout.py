"""P1 tests: TTM math and holdout-only financial output path."""

from __future__ import annotations

import pandas as pd
import pytest

from src.config import PROJECT_ROOT
from src.ingest import financials_holdout
from src.research.financials import _risk_profile, financial_analysis


def _financial_rows() -> pd.DataFrame:
    dates = pd.to_datetime(
        ["2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31"]
    )
    cash = [0.0, 10.0, 25.0, 45.0, 70.0]
    capex = [0.0, -10.0, -25.0, -45.0, -70.0]
    rows = []
    for index, day in enumerate(dates):
        values = [
            ("income", "Revenue", 100.0),
            ("income", "GrossProfit", 60.0),
            ("income", "OperatingIncome", 50.0),
            ("income", "IncomeAfterTaxes", 10.0),
            ("income", "PreTaxIncome", 12.0),
            ("income", "EPS", 1.0),
            ("balance", "TotalAssets", 100.0),
            ("balance", "Equity", 50.0),
            ("balance", "Liabilities", 50.0),
            ("balance", "CurrentAssets", 60.0),
            ("balance", "CurrentLiabilities", 30.0),
            ("balance", "Inventories", 10.0),
            ("balance", "AccountsReceivableNet", 20.0),
            ("cashflow", "NetCashInflowFromOperatingActivities", cash[index]),
            ("cashflow", "PropertyAndPlantAndEquipment", capex[index]),
        ]
        for statement, type_, value in values:
            rows.append(
                {
                    "stock_id": "TEST",
                    "date": day,
                    "statement": statement,
                    "type": type_,
                    "value": value,
                    "origin_name": type_,
                }
            )
    return pd.DataFrame(rows)


def test_ttm_uses_four_quarters_and_quarterly_cash_flow() -> None:
    result = financial_analysis(
        _financial_rows(),
        pd.DataFrame(columns=["stock_id", "date", "per", "pbr", "dividend_yield"]),
        pd.DataFrame(columns=["stock_id", "date", "close_adj"]),
        pd.DataFrame(columns=["date", "close"]),
        "TEST",
    )
    latest = result["latest"]
    assert latest["revenue_ttm_twd"] == 400.0
    assert latest["net_income_ttm_twd"] == 40.0
    assert latest["eps_ttm"] == 4.0
    assert latest["net_margin_ttm"] == pytest.approx(0.10)
    assert latest["roe_ttm"] == pytest.approx(0.80)
    assert latest["operating_cash_flow_quarterly_twd"] == 25.0
    assert latest["operating_cash_flow_ttm_twd"] == 70.0
    assert latest["capex_ttm_twd"] == 70.0
    assert latest["fcf_ttm_twd"] == 0.0
    assert latest["fcf_conversion_ttm"] == 0.0


def test_holdout_financial_output_must_stay_under_holdout() -> None:
    financials_holdout._assert_holdout_path(PROJECT_ROOT / "data" / "holdout" / "pilot")
    with pytest.raises(ValueError):
        financials_holdout._assert_holdout_path(PROJECT_ROOT / "data" / "clean" / "financials.parquet")


def test_risk_profile_adds_drawdown_and_liquidity() -> None:
    dates = pd.bdate_range("2025-01-01", periods=260)
    close = pd.Series(range(100, 360), index=dates, dtype=float)
    close.iloc[-10:] = 200.0
    prices = pd.DataFrame(
        {
            "stock_id": "TEST",
            "date": dates,
            "close_adj": close.to_numpy(),
            "turnover_twd": 1_000_000_000.0,
        }
    )
    benchmark = pd.DataFrame(
        {"date": dates, "close": pd.Series(range(100, 360), index=dates, dtype=float).to_numpy()}
    )
    risk = _risk_profile(prices, benchmark, "TEST")
    assert risk["max_drawdown_window"] < 0
    assert risk["adv20_twd"] == pytest.approx(1_000_000_000.0)
    assert risk["position_days_1e8"] == pytest.approx(1.0)
