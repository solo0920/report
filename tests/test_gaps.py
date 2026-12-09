"""True-gap classifier 規則測試。"""

from __future__ import annotations

import pandas as pd

from src.data.gaps import classify_event, limit_rate


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=["stock_id", "event_date", "before_price", "after_price", "action_type"])


def test_limit_rate_changes_in_2015() -> None:
    assert limit_rate(pd.Timestamp("2015-05-31")) == 0.07
    assert limit_rate(pd.Timestamp("2015-06-01")) == 0.10


def test_resumption_is_not_automatically_cleared() -> None:
    row = classify_event(
        stock_id="1516",
        name="test",
        date=pd.Timestamp("2021-01-04"),
        raw_prev=10.0,
        raw_open=20.0,
        raw_high=20.0,
        raw_low=20.0,
        raw_close=20.0,
        volume=1000,
        gap_days=12,
        adj_ret=1.0,
        raw_ret=1.0,
        market="twse",
        industry="test",
        listing_date=None,
        actions=_empty(),
        dividends=_empty(),
    )
    assert row["verdict"] == "unexplained_resumption"
    assert row["action"] == "investigate"


def test_zero_price_is_data_gap() -> None:
    row = classify_event(
        stock_id="1529",
        name="test",
        date=pd.Timestamp("2021-01-04"),
        raw_prev=0.0,
        raw_open=0.0,
        raw_high=0.0,
        raw_low=0.0,
        raw_close=0.0,
        volume=0,
        gap_days=1,
        adj_ret=float("nan"),
        raw_ret=float("nan"),
        market="twse",
        industry="test",
        listing_date=None,
        actions=_empty(),
        dividends=_empty(),
    )
    assert row["verdict"] == "data_gap_zero_price"
    assert row["action"] == "fix_adjustment"


def test_known_action_with_reference_is_kept() -> None:
    actions = pd.DataFrame(
        {
            "stock_id": ["1529"],
            "event_date": [pd.Timestamp("2018-12-22")],
            "before_price": [2.36],
            "after_price": [21.45],
            "action_type": ["capital_reduction"],
        }
    )
    row = classify_event(
        stock_id="1529",
        name="test",
        date=pd.Timestamp("2018-12-24"),
        raw_prev=2.36,
        raw_open=21.45,
        raw_high=22.5,
        raw_low=21.45,
        raw_close=21.45,
        volume=1000,
        gap_days=2,
        adj_ret=0.0,
        raw_ret=8.0,
        market="twse",
        industry="test",
        listing_date=None,
        actions=actions,
        dividends=_empty(),
    )
    assert row["verdict"] == "known_capital_reduction"
    assert row["action"] == "keep"
