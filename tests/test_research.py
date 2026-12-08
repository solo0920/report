"""研究管線單元測試（報酬、績效、FM、雙重排序）。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.config import Config
from src.research.metrics import double_sort, fama_macbeth, performance_stats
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
