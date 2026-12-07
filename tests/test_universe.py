"""股票宇宙測試：必須包含歷史下市櫃、排除尚未上市。"""

from __future__ import annotations

import pandas as pd

from src.clean.universe import eligible_universe


def _master() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "stock_id": pd.Series(["ALIVE", "DELISTED", "FUTURE"], dtype="string"),
            "listing_date": pd.to_datetime(["2010-01-01", "2015-01-01", "2021-01-01"]),
            "delisting_date": pd.to_datetime([None, "2020-07-01", None]),
        }
    )


def test_includes_stock_that_later_delisted() -> None:
    universe = eligible_universe(_master(), "2020-06-30")
    assert set(universe["stock_id"]) == {"ALIVE", "DELISTED"}


def test_excludes_delisted_stock_from_delisting_day() -> None:
    universe = eligible_universe(_master(), "2020-07-01")
    assert set(universe["stock_id"]) == {"ALIVE"}


def test_excludes_stock_not_yet_listed() -> None:
    universe = eligible_universe(_master(), "2020-01-01")
    assert "FUTURE" not in set(universe["stock_id"])


def test_missing_column_raises() -> None:
    import pytest

    with pytest.raises(ValueError, match="缺少欄位"):
        eligible_universe(pd.DataFrame({"stock_id": pd.Series([], dtype="string")}), "2020-01-01")
