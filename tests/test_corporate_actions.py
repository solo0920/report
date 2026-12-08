"""公司行動與還原價連續性測試。"""

from __future__ import annotations

import pandas as pd
import pytest

from src.ingest.corporate_actions import _records
from src.ingest.finmind import _adjust_prices


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2014-08-25", "2014-09-09"]),
            "open": [7.4, 80.5],
            "max": [7.6, 80.5],
            "min": [7.4, 74.0],
            "close": [7.5, 75.5],
        }
    )


def test_capital_reduction_reference_price_removes_jump() -> None:
    adjusted = _adjust_prices(
        _frame(),
        [],
        pd.DataFrame(
            {
                "event_date": ["2014-09-09"],
                "before_price": [7.5],
                "after_price": [75.5],
                "action_type": ["capital_reduction"],
                "source": ["finmind_capital_reduction"],
            }
        ),
    )
    assert adjusted.loc[0, "close"] == pytest.approx(75.5)
    assert adjusted.loc[1, "close"] == pytest.approx(75.5)
    returns = adjusted["close"].pct_change()
    assert returns.iloc[1] == pytest.approx(0.0, abs=1e-12)


def test_same_day_action_wins_over_dividend_without_double_adjustment() -> None:
    adjusted = _adjust_prices(
        _frame(),
        [{"date": "2014-09-09", "before_price": 7.5, "after_price": 6.75}],
        pd.DataFrame(
            {
                "event_date": ["2014-09-09"],
                "before_price": [7.5],
                "after_price": [75.5],
                "action_type": ["capital_reduction"],
                "source": ["finmind_capital_reduction"],
            }
        ),
    )
    assert adjusted.loc[0, "close"] == pytest.approx(75.5)
    assert adjusted.loc[1, "close"] == pytest.approx(75.5)


def test_split_reference_price_scales_history() -> None:
    adjusted = _adjust_prices(
        pd.DataFrame(
            {
                "date": pd.to_datetime(["2025-06-17", "2025-06-18"]),
                "open": [188.0, 47.0],
                "max": [190.0, 48.0],
                "min": [187.0, 46.0],
                "close": [188.65, 47.16],
            }
        ),
        [],
        pd.DataFrame(
            {
                "event_date": ["2025-06-18"],
                "before_price": [188.65],
                "after_price": [47.16],
                "action_type": ["split"],
                "source": ["finmind_split"],
            }
        ),
    )
    assert adjusted.loc[0, "close"] == pytest.approx(47.16)


def test_records_normalizes_capital_reduction() -> None:
    rows = _records(
        [
            {
                "date": "2014-09-09",
                "ClosingPriceonTheLastTradingDay": "7.5",
                "PostReductionReferencePrice": "75.5",
                "ReasonforCapitalReduction": "Cash refund",
            }
        ],
        stock_id="2408",
        action_type="capital_reduction",
        before_key="ClosingPriceonTheLastTradingDay",
        after_key="PostReductionReferencePrice",
        reason_key="ReasonforCapitalReduction",
        source="finmind_capital_reduction",
    )
    assert rows == [
        {
            "stock_id": "2408",
            "event_date": "2014-09-09",
            "action_type": "capital_reduction",
            "before_price": 7.5,
            "after_price": 75.5,
            "reason": "Cash refund",
            "source": "finmind_capital_reduction",
        }
    ]
