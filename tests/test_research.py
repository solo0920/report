"""研究管線單元測試（報酬、績效、FM、雙重排序）。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.config import Config
from src.research.metrics import (
    concentration_table,
    double_sort,
    fama_macbeth,
    multiple_testing_table,
    performance_stats,
)
from src.research.returns import attach_forward_returns


def test_attach_forward_returns_uses_open_and_close(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", periods=25)
    prices = pd.DataFrame(
        {
            "stock_id": pd.Series(["A"] * len(calendar), dtype="string"),
            "date": calendar,
            "open_adj": 100.0,
            "high_adj": 111.0,
            "low_adj": 99.0,
            "close_adj": 110.0,
            "volume_shares": 1_000_000.0,
            "turnover_twd": 100_000_000.0,
            "open_limit_up": pd.Series([False] * len(calendar), dtype=bool),
            "open_limit_down": pd.Series([False] * len(calendar), dtype=bool),
        }
    )
    events = pd.DataFrame(
        {
            "stock_id": pd.Series(["A"], dtype="string"),
            "revenue_month": pd.to_datetime(["2024-01-01"]),
            "entry_date": [calendar[0]],
        }
    )
    result = attach_forward_returns(events, prices, base_config, holding_days=20).iloc[0]

    assert result["gross_return"] == pytest.approx(0.10)
    assert result["exit_date"] == calendar[19]
    assert bool(result["entry_tradable"]) is True


def test_attach_forward_returns_holds_until_next_rebalance(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", "2024-04-30")
    open_price = pd.Series(100.0, index=calendar)
    open_price.loc[pd.Timestamp("2024-03-11")] = 110.0
    open_price.loc[pd.Timestamp("2024-04-11")] = 121.0
    prices = pd.DataFrame(
        {
            "stock_id": pd.Series(["A"] * len(calendar), dtype="string"),
            "date": calendar,
            "open_adj": open_price.to_numpy(),
            "high_adj": open_price.to_numpy(),
            "low_adj": open_price.to_numpy(),
            "close_adj": 100.0,
            "volume_shares": 1_000_000.0,
            "turnover_twd": 100_000_000.0,
            "open_limit_up": pd.Series([False] * len(calendar), dtype=bool),
            "open_limit_down": pd.Series([False] * len(calendar), dtype=bool),
        }
    )
    events = pd.DataFrame(
        {
            "stock_id": pd.Series(["A", "A"], dtype="string"),
            "revenue_month": pd.to_datetime(["2024-01-01", "2024-02-01"]),
            "entry_date": [pd.Timestamp("2024-02-12"), pd.Timestamp("2024-03-11")],
        }
    )
    benchmark = pd.DataFrame(
        {
            "date": calendar,
            "close": 100.0,
        }
    )
    benchmark.loc[benchmark["date"] == pd.Timestamp("2024-03-11"), "close"] = 105.0
    benchmark.loc[benchmark["date"] == pd.Timestamp("2024-04-11"), "close"] = 110.25

    result = attach_forward_returns(events, prices, base_config, benchmark=benchmark)

    january = result.iloc[0]
    february = result.iloc[1]
    assert january["exit_date"] == pd.Timestamp("2024-03-11")
    assert january["exit_price"] == pytest.approx(110.0)
    assert january["gross_return"] == pytest.approx(0.10)
    assert january["benchmark_return"] == pytest.approx(0.05)
    assert february["exit_date"] == pd.Timestamp("2024-04-11")
    assert february["gross_return"] == pytest.approx(0.10)
    assert february["benchmark_return"] == pytest.approx(0.05)
    assert february["holding_days"] > 20


def test_attach_forward_returns_blocks_limit_up_entry(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", periods=25)
    prices = pd.DataFrame(
        {
            "stock_id": pd.Series(["A"] * len(calendar), dtype="string"),
            "date": calendar,
            "open_adj": 100.0,
            "high_adj": 111.0,
            "low_adj": 99.0,
            "close_adj": 110.0,
            "volume_shares": 1_000_000.0,
            "turnover_twd": 100_000_000.0,
            "open_limit_up": pd.Series([True] + [False] * (len(calendar) - 1), dtype=bool),
            "open_limit_down": pd.Series([False] * len(calendar), dtype=bool),
        }
    )
    events = pd.DataFrame(
        {
            "stock_id": pd.Series(["A"], dtype="string"),
            "revenue_month": pd.to_datetime(["2024-01-01"]),
            "entry_date": [calendar[0]],
        }
    )
    result = attach_forward_returns(events, prices, base_config, holding_days=20).iloc[0]
    assert np.isnan(result["gross_return"])
    assert bool(result["entry_limit_up"]) is True


def test_attach_forward_returns_flags_adjustment_jump(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", periods=25)
    close = np.full(len(calendar), 100.0)
    close[5:] = 200.0  # 未處理的企業行動造成 +100% 跳空
    prices = pd.DataFrame(
        {
            "stock_id": pd.Series(["A"] * len(calendar), dtype="string"),
            "date": calendar,
            "open_adj": close,
            "high_adj": close,
            "low_adj": close,
            "close_adj": close,
            "volume_shares": 1_000_000.0,
            "turnover_twd": 100_000_000.0,
            "open_limit_up": pd.Series([False] * len(calendar), dtype=bool),
            "open_limit_down": pd.Series([False] * len(calendar), dtype=bool),
        }
    )
    events = pd.DataFrame(
        {
            "stock_id": pd.Series(["A"], dtype="string"),
            "revenue_month": pd.to_datetime(["2024-01-01"]),
            "entry_date": [calendar[0]],
        }
    )
    result = attach_forward_returns(events, prices, base_config, holding_days=20).iloc[0]
    assert bool(result["data_issue"]) is True
    assert np.isnan(result["gross_return"])


def test_multiple_testing_table_applies_holm_and_bh() -> None:
    fm = pd.DataFrame(
        [
            {"model": "SURP + controls", "variable": "surp", "mean": 0.01, "t_lag3": 5.0},
            {
                "model": "Full + interactions",
                "variable": "foreign_pre20",
                "mean": 0.001,
                "t_lag3": 0.5,
            },
            {
                "model": "Full + interactions",
                "variable": "trust_pre20",
                "mean": 0.002,
                "t_lag3": 1.8,
            },
            {
                "model": "Full + interactions",
                "variable": "surp_x_foreign",
                "mean": 0.0005,
                "t_lag3": 0.6,
            },
            {
                "model": "Full + interactions",
                "variable": "surp_x_trust",
                "mean": 0.0008,
                "t_lag3": 0.9,
            },
        ]
    )
    robustness = pd.DataFrame(
        [
            {
                "version": "R1",
                "label": "R1",
                "status": "ok",
                "ann_return": -0.03,
                "t_stat": -1.0,
            },
            {
                "version": "R2",
                "label": "R2",
                "status": "ok",
                "ann_return": -0.02,
                "t_stat": -2.5,
            },
            {
                "version": "R8",
                "label": "R8",
                "status": "same",
                "ann_return": -0.05,
                "t_stat": -3.0,
            },
        ]
    )
    table = multiple_testing_table(fm, robustness)

    assert set(table["family"]) == {"factor", "robustness"}
    assert not table["test"].str.contains("R8").any()
    assert (table["holm_p"] >= table["p_value"] - 1e-12).all()
    assert (table["bh_p"] >= table["p_value"] - 1e-12).all()
    assert table["holm_significant"].dtype == bool
    assert table["bh_significant"].dtype == bool


def test_concentration_table_reports_top_contributors() -> None:
    contributions = pd.DataFrame(
        {
            "revenue_month": pd.to_datetime(
                ["2020-01-01"] * 4 + ["2020-02-01"] * 4
            ),
            "stock_id": pd.Series(["A", "B", "C", "D"] * 2, dtype="string"),
            "contribution": [0.03, 0.02, -0.01, 0.01, 0.04, 0.01, -0.02, 0.0],
        }
    )
    universe = pd.DataFrame(
        {
            "stock_id": pd.Series(["A", "B", "C", "D"], dtype="string"),
            "name": ["A", "B", "C", "D"],
            "industry": ["Tech", "Tech", "Finance", "Finance"],
        }
    )
    result = concentration_table(contributions, universe)

    assert result["n_stocks"] == 4
    assert result["top_stocks"][0]["stock_id"] == "A"
    assert result["top_stocks"][0]["contribution"] == pytest.approx(0.07)
    assert result["top_industries"][0]["industry"] == "Tech"
    assert 0.0 <= result["top5_abs_share"] <= 1.0
    assert 0.0 <= result["avg_max_stock_share"] <= 1.0


def test_performance_stats() -> None:
    stats = performance_stats(pd.Series([0.01, 0.02, -0.01, 0.03]))
    assert stats["n_months"] == 4
    assert stats["total_return"] == pytest.approx(1.01 * 1.02 * 0.99 * 1.03 - 1)
    assert stats["hit_rate"] == pytest.approx(0.75)
    assert stats["max_drawdown"] <= 0


def test_fama_macbeth_recovers_positive_premium() -> None:
    rng = np.random.default_rng(42)
    rows = []
    for month in pd.period_range("2015-01", periods=36, freq="M"):
        factor = rng.normal(size=30)
        returns = 0.02 * factor + rng.normal(scale=0.005, size=30)
        for stock in range(30):
            rows.append(
                {
                    "revenue_month": month.to_timestamp(),
                    "stock_id": f"S{stock:02d}",
                    "gross_return": float(returns[stock]),
                    "factor": float(factor[stock]),
                }
            )
    summary, raw = fama_macbeth(
        pd.DataFrame(rows),
        return_col="gross_return",
        factors=["factor"],
        min_names=20,
    )
    assert not raw.empty
    factor_row = summary.loc[summary["variable"] == "factor"].iloc[0]
    assert factor_row["mean"] == pytest.approx(0.02, abs=0.005)
    assert factor_row["t_lag0"] > 3


def test_double_sort_shape_and_direction() -> None:
    rows = []
    for stock in range(60):
        rows.append(
            {
                "revenue_month": pd.Timestamp("2020-01-01"),
                "stock_id": f"S{stock:02d}",
                "surp": float(stock),
                "chip": float(stock),
                "gross_return": stock * 0.001,
            }
        )
    detail, matrix = double_sort(
        pd.DataFrame(rows),
        factor_col="surp",
        chip_col="chip",
        n_groups=3,
        min_names=20,
    )
    assert not detail.empty
    assert matrix.shape == (3, 3)
    assert matrix.iloc[-1, -1] > matrix.iloc[0, 0]
