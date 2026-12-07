"""訊號日／進場日解析測試（含週末與缺公告日）。"""

from __future__ import annotations

import pandas as pd
import pytest

from src.signals.dates import resolve_entry_dates, trading_days_from_prices


def _events() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "stock_id": pd.Series(["A", "B", "C"], dtype="string"),
            "revenue_month": pd.to_datetime(["2024-01-01", "2024-01-01", "2024-01-01"]),
            "announce_date": pd.to_datetime(["2024-01-03", "2024-01-05", None]),
        }
    )


def test_actual_policy_enters_next_trading_day(config_factory) -> None:
    cfg = config_factory({"events.announcement_date_policy": "actual"})
    calendar = pd.bdate_range("2024-01-01", "2024-01-31")
    result = resolve_entry_dates(_events(), calendar, cfg).set_index("stock_id")

    assert result.loc["A", "signal_date"] == pd.Timestamp("2024-01-03")
    assert result.loc["A", "entry_date"] == pd.Timestamp("2024-01-04")
    # 週五公告 → 下週一開盤
    assert result.loc["B", "entry_date"] == pd.Timestamp("2024-01-08")
    assert pd.isna(result.loc["C", "entry_date"])
    assert result.loc["C", "date_source"] == "missing"


def test_conservative_policy_uses_next_month_11th(config_factory) -> None:
    cfg = config_factory({"events.announcement_date_policy": "conservative"})
    events = pd.DataFrame(
        {
            "stock_id": pd.Series(["A", "B"], dtype="string"),
            "revenue_month": pd.to_datetime(["2023-12-01", "2024-01-01"]),
            "announce_date": pd.to_datetime([None, None]),
        }
    )
    calendar = pd.bdate_range("2024-01-01", "2024-03-29")
    result = resolve_entry_dates(events, calendar, cfg).set_index("stock_id")

    # 2024-01-11 為週四
    assert result.loc["A", "signal_date"] == pd.Timestamp("2024-01-11")
    assert result.loc["A", "entry_date"] == pd.Timestamp("2024-01-11")
    assert result.loc["A", "date_source"] == "conservative"
    # 2024-02-11 為週日 → 順延至 2024-02-12 週一
    assert result.loc["B", "signal_date"] == pd.Timestamp("2024-02-11")
    assert result.loc["B", "entry_date"] == pd.Timestamp("2024-02-12")


def test_trading_days_from_prices_deduplicates_and_normalizes() -> None:
    prices = pd.DataFrame(
        {
            "date": pd.to_datetime(
                ["2024-01-02 13:30", "2024-01-02 00:00", "2024-01-03 00:00"]
            )
        }
    )
    calendar = trading_days_from_prices(prices)
    assert list(calendar) == [pd.Timestamp("2024-01-02"), pd.Timestamp("2024-01-03")]


def test_empty_calendar_raises() -> None:
    with pytest.raises(ValueError, match="交易日曆"):
        trading_days_from_prices(pd.DataFrame({"date": pd.to_datetime([])}))
