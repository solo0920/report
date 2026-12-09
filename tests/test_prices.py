"""還原價連續性檢查測試。"""

from __future__ import annotations

import pandas as pd
import pytest

from src.clean.prices import flag_abnormal_returns
from src.ingest.finmind import _clean_prices


def test_flags_jump_beyond_limit() -> None:
    prices = pd.DataFrame(
        {
            "stock_id": pd.Series(["A", "A", "A", "A", "B"], dtype="string"),
            "date": pd.to_datetime(
                ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05", "2024-01-02"]
            ),
            "close_adj": [100.0, 105.0, 96.6, 120.0, 50.0],
        }
    )
    flagged = flag_abnormal_returns(prices, max_abs_return=0.11)

    assert len(flagged) == 1
    assert flagged.iloc[0]["stock_id"] == "A"
    assert flagged.iloc[0]["date"] == pd.Timestamp("2024-01-05")
    assert flagged.iloc[0]["ret"] == pytest.approx(120.0 / 96.6 - 1.0)


def test_first_observation_is_not_flagged() -> None:
    prices = pd.DataFrame(
        {
            "stock_id": pd.Series(["A", "B"], dtype="string"),
            "date": pd.to_datetime(["2024-01-02", "2024-01-02"]),
            "close_adj": [10.0, 500.0],
        }
    )
    assert flag_abnormal_returns(prices, max_abs_return=0.11).empty


def test_invalid_threshold_raises() -> None:
    prices = pd.DataFrame(
        {
            "stock_id": pd.Series(["A"], dtype="string"),
            "date": pd.to_datetime(["2024-01-02"]),
            "close_adj": [10.0],
        }
    )
    with pytest.raises(ValueError, match="正數"):
        flag_abnormal_returns(prices, max_abs_return=0.0)


def test_zero_price_is_missing_not_a_return() -> None:
    rows = [
        {
            "date": "2024-01-02",
            "open": 10.0,
            "max": 10.0,
            "min": 10.0,
            "close": 10.0,
            "Trading_Volume": 100,
            "Trading_money": 1000,
        },
        {
            "date": "2024-01-03",
            "open": 0.0,
            "max": 0.0,
            "min": 0.0,
            "close": 0.0,
            "Trading_Volume": 0,
            "Trading_money": 0,
        },
        {
            "date": "2024-01-04",
            "open": 12.0,
            "max": 12.0,
            "min": 12.0,
            "close": 12.0,
            "Trading_Volume": 100,
            "Trading_money": 1200,
        },
    ]
    prices = _clean_prices("A", rows, [], None)
    assert len(prices) == 3
    assert pd.isna(prices.loc[1, "close_adj"])
    assert pd.isna(prices["close_adj"].pct_change(fill_method=None).iloc[2])
