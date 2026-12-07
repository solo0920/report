"""訊號日與進場日解析。

主版本（actual）：使用實際公告日，於公告日之後的下一個交易日開盤進場。
保守版本（conservative）：統一次月 11 日（遇非交易日順延）進場（SPEC 第 4 節）。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Config, ConfigError


def trading_days_from_prices(prices: pd.DataFrame) -> pd.DatetimeIndex:
    """從日行情取得排序、去重、正規化後的交易日曆。"""
    if "date" not in prices.columns:
        raise ValueError("日行情缺少 date 欄位")
    calendar = pd.DatetimeIndex(
        pd.to_datetime(prices["date"]).dt.normalize().dropna().unique()
    ).sort_values()
    if calendar.empty:
        raise ValueError("日行情為空，無法建立交易日曆")
    return calendar


def resolve_entry_dates(
    events: pd.DataFrame, trading_days: pd.DatetimeIndex, cfg: Config
) -> pd.DataFrame:
    """替每筆月營收事件加上訊號日、進場日與日期來源。

    輸入：`events` 需有 stock_id、revenue_month、announce_date；
          `trading_days` 為交易日曆；policy 讀自 `events.announcement_date_policy`。
    輸出：原欄位加上 signal_date、entry_date、date_source。

    Point-in-time：
      - actual：訊號日 = 實際公告日；進場日 = 嚴格晚於公告日的第一個交易日。
        缺公告日者 entry_date 為 NaT，date_source = "missing"，由呼叫端排除並計數。
      - conservative：訊號日 = 次月 `conservative_entry_day` 日；進場日 = 該日或之後
        第一個交易日（避開週末與假日）。
    """
    required = {"stock_id", "revenue_month", "announce_date"}
    missing = required.difference(events.columns)
    if missing:
        raise ValueError(f"事件表缺少欄位：{sorted(missing)}")

    calendar = _normalize_calendar(trading_days)
    policy = cfg.require("events.announcement_date_policy")
    out = events.copy()

    if policy == "actual":
        signal = pd.to_datetime(out["announce_date"], errors="coerce")
        source = pd.Series(
            np.where(signal.isna(), "missing", "actual"),
            index=out.index,
            dtype="string",
        )
        entry = _lookup_trading_day(calendar, signal, strict=True)
    elif policy == "conservative":
        months = pd.PeriodIndex(pd.to_datetime(out["revenue_month"]), freq="M")
        next_month = (months + 1).to_timestamp()
        entry_day = int(cfg.require("events.conservative_entry_day"))
        day_offset = np.minimum(entry_day - 1, next_month.days_in_month.to_numpy() - 1)
        signal = pd.Series(
            next_month + pd.to_timedelta(day_offset, unit="D"),
            index=out.index,
        )
        source = pd.Series("conservative", index=out.index, dtype="string")
        entry = _lookup_trading_day(calendar, signal, strict=False)
    else:
        raise ConfigError(
            "events.announcement_date_policy 必須是 'actual' 或 'conservative'，"
            f"目前為 {policy!r}"
        )

    out["signal_date"] = signal.to_numpy()
    out["entry_date"] = entry.to_numpy()
    out["date_source"] = source
    return out


def _normalize_calendar(trading_days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    calendar = pd.DatetimeIndex(pd.to_datetime(trading_days)).normalize().unique().sort_values()
    if calendar.empty:
        raise ValueError("交易日曆為空")
    return calendar


def _lookup_trading_day(
    calendar: pd.DatetimeIndex, dates: pd.Series, *, strict: bool
) -> pd.Series:
    """向量化查找交易日；strict=True 取嚴格晚於 dates 的第一天。"""
    values = np.full(len(dates), np.datetime64("NaT"), dtype="datetime64[ns]")
    valid = dates.notna().to_numpy()
    if valid.any():
        query = pd.DatetimeIndex(dates.loc[valid])
        positions = calendar.searchsorted(query, side="right" if strict else "left")
        in_range = positions < len(calendar)
        valid_positions = np.flatnonzero(valid)[in_range]
        values[valid_positions] = calendar[positions[in_range]].to_numpy()
    return pd.Series(values, index=dates.index)