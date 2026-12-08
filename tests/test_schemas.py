"""Schema 檢查測試。"""

from __future__ import annotations

import pandas as pd
import pytest

from src.schemas import (
    BENCHMARK_INDEX,
    DAILY_PRICES,
    MONTHLY_REVENUE,
    SECURITY_MASTER,
    SchemaError,
    validate_table,
)


def _monthly_revenue() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "stock_id": pd.Series(["1101"], dtype="string"),
            "revenue_month": pd.to_datetime(["2020-01-01"]),
            "revenue": [100.0],
            "announce_date": pd.to_datetime(["2020-02-10"]),
        }
    )


def _daily_prices() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "stock_id": pd.Series(["1101"], dtype="string"),
            "date": pd.to_datetime(["2020-01-02"]),
            "open_adj": [10.0],
            "high_adj": [10.5],
            "low_adj": [9.8],
            "close_adj": [10.2],
            "volume_shares": [1_000_000.0],
            "turnover_twd": [10_200_000.0],
            "open_limit_up": pd.Series([False], dtype=bool),
            "open_limit_down": pd.Series([False], dtype=bool),
        }
    )


def test_valid_tables_pass() -> None:
    validate_table(_monthly_revenue(), MONTHLY_REVENUE)
    validate_table(_daily_prices(), DAILY_PRICES)
    benchmark = pd.DataFrame(
        {
            "index_id": pd.Series(["TAIEX_TR"], dtype="string"),
            "date": pd.to_datetime(["2020-01-02"]),
            "close": [100.0],
        }
    )
    validate_table(benchmark, BENCHMARK_INDEX)


def test_missing_column_raises() -> None:
    frame = _monthly_revenue().drop(columns=["revenue"])
    with pytest.raises(SchemaError, match="缺少欄位"):
        validate_table(frame, MONTHLY_REVENUE)


def test_wrong_dtype_raises() -> None:
    frame = _monthly_revenue()
    frame["revenue"] = ["100"]
    with pytest.raises(SchemaError, match="型別"):
        validate_table(frame, MONTHLY_REVENUE)


def test_non_nullable_column_with_missing_value_raises() -> None:
    frame = _monthly_revenue()
    frame.loc[0, "revenue"] = None
    with pytest.raises(SchemaError, match="缺失值"):
        validate_table(frame, MONTHLY_REVENUE)


def test_nullable_announce_date_passes() -> None:
    frame = _monthly_revenue()
    frame["announce_date"] = pd.NaT
    validate_table(frame, MONTHLY_REVENUE)


def test_duplicate_primary_key_raises() -> None:
    frame = pd.concat([_monthly_revenue(), _monthly_revenue()], ignore_index=True)
    with pytest.raises(SchemaError, match="重複"):
        validate_table(frame, MONTHLY_REVENUE)


def test_null_primary_key_raises() -> None:
    frame = _monthly_revenue()
    frame["stock_id"] = pd.Series([pd.NA], dtype="string")
    with pytest.raises(SchemaError):
        validate_table(frame, MONTHLY_REVENUE)


def test_security_master_delisting_nullable() -> None:
    frame = pd.DataFrame(
        {
            "stock_id": pd.Series(["1101"], dtype="string"),
            "name": pd.Series(["台泥"], dtype="string"),
            "market": pd.Series(["TWSE"], dtype="string"),
            "listing_date": pd.to_datetime(["1962-02-09"]),
            "delisting_date": pd.to_datetime([None]),
        }
    )
    validate_table(frame, SECURITY_MASTER)
