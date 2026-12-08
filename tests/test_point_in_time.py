"""Point-in-time 宇宙過濾測試。"""

from __future__ import annotations

import pandas as pd

from src.universe.point_in_time import universe_as_of, universe_schedule


def test_universe_as_of_filters_listing_and_delisting() -> None:
    frame = pd.DataFrame(
        {
            "stock_id": ["A", "B", "C", "D"],
            "listing_date": ["2010-01-01", "2015-01-01", None, "2020-01-01"],
            "delisting_date": [None, None, "2018-01-01", None],
        }
    )
    result = universe_as_of(frame, "2017-01-01")
    assert set(result["stock_id"]) == {"A", "B", "C"}
    assert result["as_of"].iloc[0] == "2017-01-01"


def test_universe_schedule_counts_by_month() -> None:
    frame = pd.DataFrame(
        {
            "stock_id": ["A", "B"],
            "listing_date": ["2010-01-01", "2020-06-01"],
            "delisting_date": [None, None],
        }
    )
    rows = universe_schedule(frame, "2020-01-31", "2020-07-31")
    assert rows[0]["n"] == 1
    assert rows[-1]["n"] == 2
    assert rows[0]["as_of"].endswith("-31")
