"""還原價連續性檢查測試。"""

from __future__ import annotations

import pandas as pd
import pytest

from src.clean.prices import flag_abnormal_returns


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
