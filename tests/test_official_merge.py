"""官方快照合併的 anchored return、parity 與 idempotency 測試。"""

from __future__ import annotations

import pandas as pd

from src.ingest.official_merge import (
    merge_price_frames,
    merge_revenue_frames,
    merge_valuation_frames,
)


def _local_price(stock_id: str, date: str, close: float) -> dict:
    return {
        "stock_id": stock_id,
        "date": pd.Timestamp(date),
        "open_adj": close,
        "high_adj": close,
        "low_adj": close,
        "close_adj": close,
        "volume_shares": 1000.0,
        "turnover_twd": 1000.0 * close,
        "open_limit_up": False,
        "open_limit_down": False,
    }


def _official_price(
    stock_id: str,
    date: str,
    *,
    open_raw: float,
    high_raw: float,
    low_raw: float,
    close_raw: float,
    prev_close_raw: float,
) -> dict:
    return {
        "stock_id": stock_id,
        "date": pd.Timestamp(date),
        "open_raw": open_raw,
        "high_raw": high_raw,
        "low_raw": low_raw,
        "close_raw": close_raw,
        "prev_close_raw": prev_close_raw,
        "volume_shares": 2000.0,
        "turnover_twd": 5000.0,
    }


def test_merge_valuation_adds_only_new_dates_and_reports_conflict() -> None:
    local = pd.DataFrame(
        [
            {
                "stock_id": "2330",
                "date": pd.Timestamp("2026-12-08"),
                "pbr": 6.0,
                "per": 25.0,
                "dividend_yield": 2.0,
            }
        ]
    )
    official = pd.DataFrame(
        [
            {
                "stock_id": "2330",
                "date": pd.Timestamp("2026-12-08"),
                "pbr": 6.5,
                "per": 25.0,
                "dividend_yield": 2.0,
            },
            {
                "stock_id": "2330",
                "date": pd.Timestamp("2026-12-09"),
                "pbr": 6.1,
                "per": 25.2,
                "dividend_yield": 2.1,
            },
        ]
    )
    combined, fresh, report = merge_valuation_frames(official, local)
    assert len(fresh) == 1
    assert combined["date"].max() == pd.Timestamp("2026-12-09")
    assert report.matched_rows == 1
    assert report.conflict_count == 1
    # 保留本地值，不被官方覆蓋
    assert combined.loc[
        combined["date"] == pd.Timestamp("2026-12-08"), "pbr"
    ].iloc[0] == 6.0


def test_merge_revenue_keeps_local_value_on_mismatch() -> None:
    local = pd.DataFrame(
        [
            {
                "stock_id": "2330",
                "revenue_month": pd.Timestamp("2026-10-01"),
                "revenue": 1000.0,
                "announce_date": pd.NaT,
            }
        ]
    )
    official = pd.DataFrame(
        [
            {
                "stock_id": "2330",
                "revenue_month": pd.Timestamp("2026-10-01"),
                "revenue": 2000.0,
                "announce_date": None,
            },
            {
                "stock_id": "2330",
                "revenue_month": pd.Timestamp("2026-11-01"),
                "revenue": 3000.0,
                "announce_date": None,
            },
        ]
    )
    combined, fresh, report = merge_revenue_frames(official, local)
    assert len(fresh) == 1
    assert report.conflict_count == 1
    assert combined.loc[
        combined["revenue_month"] == pd.Timestamp("2026-10-01"), "revenue"
    ].iloc[0] == 1000.0


def test_merge_prices_uses_anchored_return() -> None:
    local = pd.DataFrame([_local_price("2330", "2026-12-08", 50.0)])
    official = pd.DataFrame(
        [
            _official_price(
                "2330",
                "2026-12-09",
                open_raw=108.0,
                high_raw=112.0,
                low_raw=105.0,
                close_raw=111.0,
                prev_close_raw=100.0,
            )
        ]
    )
    combined, fresh, report = merge_price_frames(
        official,
        local,
        previous_trading_date=pd.Timestamp("2026-12-08"),
    )
    assert report.new_rows == 1
    row = fresh.iloc[0]
    # factor = 50 / 100 = 0.5
    assert row["close_adj"] == 55.5
    assert row["open_adj"] == 54.0
    assert row["volume_shares"] == 2000.0
    assert combined["date"].max() == pd.Timestamp("2026-12-09")


def test_merge_prices_skips_gap_without_reference_day() -> None:
    local = pd.DataFrame([_local_price("2330", "2026-12-05", 50.0)])
    official = pd.DataFrame(
        [
            _official_price(
                "2330",
                "2026-12-09",
                open_raw=108.0,
                high_raw=112.0,
                low_raw=105.0,
                close_raw=111.0,
                prev_close_raw=100.0,
            )
        ]
    )
    combined, fresh, report = merge_price_frames(
        official,
        local,
        previous_trading_date=pd.Timestamp("2026-12-08"),
    )
    assert fresh.empty
    assert report.skipped_counts == {"gap_before_snapshot": 1}
    assert combined["date"].max() == pd.Timestamp("2026-12-05")


def test_merge_prices_detects_same_date_return_conflict() -> None:
    local = pd.DataFrame(
        [
            _local_price("2330", "2026-12-08", 100.0),
            _local_price("2330", "2026-12-09", 120.0),
        ]
    )
    official = pd.DataFrame(
        [
            _official_price(
                "2330",
                "2026-12-09",
                open_raw=110.0,
                high_raw=112.0,
                low_raw=109.0,
                close_raw=111.0,
                prev_close_raw=100.0,
            )
        ]
    )
    combined, fresh, report = merge_price_frames(
        official,
        local,
        previous_trading_date=pd.Timestamp("2026-12-08"),
    )
    assert fresh.empty
    assert report.matched_rows == 1
    assert report.conflict_count == 1
    assert len(combined) == 2


def test_merge_prices_is_idempotent_after_first_merge() -> None:
    local = pd.DataFrame([_local_price("2330", "2026-12-08", 50.0)])
    official = pd.DataFrame(
        [
            _official_price(
                "2330",
                "2026-12-09",
                open_raw=108.0,
                high_raw=112.0,
                low_raw=105.0,
                close_raw=111.0,
                prev_close_raw=100.0,
            )
        ]
    )
    combined, fresh, _ = merge_price_frames(
        official,
        local,
        previous_trading_date=pd.Timestamp("2026-12-08"),
    )
    assert len(fresh) == 1
    combined_again, fresh_again, report = merge_price_frames(
        official,
        combined,
        previous_trading_date=pd.Timestamp("2026-12-08"),
    )
    assert fresh_again.empty
    assert report.matched_rows == 1
    assert report.conflict_count == 0
    assert len(combined_again) == 2
