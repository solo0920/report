"""法人籌碼時窗特徵。

SPEC.md 第 6 節預先固定的時窗（投信、外資分開）：
  - 公告前 20 日買超佔成交量比（提前卡位）
  - 公告前 5 日買超佔成交量比（近端卡位）
  - 公告後 1 日（進場當日）動向（追價或倒貨）

Point-in-time：pre 時窗只使用訊號日之前已完成的交易日；post1 使用進場日當天。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Config


def compute_chip_features(
    events: pd.DataFrame,
    flows: pd.DataFrame,
    prices: pd.DataFrame,
    cfg: Config,
) -> pd.DataFrame:
    """計算每筆事件的法人籌碼特徵。

    輸入：
      - `events`：需有 stock_id、signal_date、entry_date。
      - `flows`：三大法人日資料，含 stock_id、date 與 `{investor}_net_shares`。
      - `prices`：日行情，含 stock_id、date、volume_shares（股數）。
    輸出：`events` 加上 `{investor}_{pre20,pre5,post1}` 共 6 欄（買超股數／成交量股數）。

    約定：法人資料缺列視為當日無買賣超；行情缺列視為無成交（成交量 0），
    因此分母為 0 的比率為 NaN。時窗長度不足亦為 NaN。
    """
    required_events = {"stock_id", "signal_date", "entry_date"}
    _require_columns(events, required_events, "事件表")
    required_flows = {"stock_id", "date"}
    _require_columns(flows, required_flows, "法人資料")
    required_prices = {"stock_id", "date", "volume_shares"}
    _require_columns(prices, required_prices, "日行情")

    investors = list(cfg.require("chips.investors"))
    windows = {
        str(name): int(days)
        for name, days in cfg.require("chips.pre_windows_trading_days").items()
    }
    include_post = bool(cfg.require("chips.post_entry_day"))

    calendar = (
        pd.DatetimeIndex(
            pd.to_datetime(prices["date"]).dt.normalize().dropna().unique()
        ).sort_values()
    )
    if calendar.empty:
        raise ValueError("日行情為空，無法建立交易日曆")

    prices = prices.assign(date=pd.to_datetime(prices["date"]).dt.normalize())
    flows = flows.assign(date=pd.to_datetime(flows["date"]).dt.normalize())

    flow_dates = pd.DatetimeIndex(flows["date"].dropna().unique()).normalize().unique()
    unknown_dates = flow_dates.difference(calendar)
    if len(unknown_dates):
        sample = ", ".join(str(date.date()) for date in unknown_dates[:5])
        raise ValueError(f"法人資料含非交易日（例：{sample}），請先對齊交易日曆")

    volume = (
        prices.pivot_table(
            index="date", columns="stock_id", values="volume_shares", aggfunc="sum"
        )
        .reindex(calendar)
        .fillna(0.0)
    )

    result = events.copy()
    signal_dates = pd.to_datetime(result["signal_date"])
    entry_dates = pd.to_datetime(result["entry_date"])
    stocks = result["stock_id"]

    for investor in investors:
        net_column = f"{investor}_net_shares"
        if net_column not in flows.columns:
            raise ValueError(f"法人資料缺少欄位：{net_column}")
        net = (
            flows.pivot_table(
                index="date", columns="stock_id", values=net_column, aggfunc="sum"
            )
            .reindex(calendar)
            .fillna(0.0)
        )
        for window_name, days in windows.items():
            net_sum = _lookup_pre_window(net, calendar, days, signal_dates, stocks)
            volume_sum = _lookup_pre_window(volume, calendar, days, signal_dates, stocks)
            result[f"{investor}_{window_name}"] = _safe_ratio(net_sum, volume_sum)

        if include_post:
            net_day = _lookup_on_day(net, calendar, entry_dates, stocks)
            volume_day = _lookup_on_day(volume, calendar, entry_dates, stocks)
            result[f"{investor}_post1"] = _safe_ratio(net_day, volume_day)

    return result


def _lookup_pre_window(
    wide: pd.DataFrame,
    calendar: pd.DatetimeIndex,
    window: int,
    signal_dates: pd.Series,
    stocks: pd.Series,
) -> pd.Series:
    """取「訊號日之前」最近 window 個交易日的加總。

    公告當天不納入（signal_date 可能不是交易日，故以日曆定位）。
    """
    if window <= 0:
        raise ValueError("籌碼時窗必須為正整數")

    rolled = wide.rolling(window=window, min_periods=window).sum()
    # 嚴格早於 signal_date 的交易日數量；減 1 後指向最近一個已完成交易日
    positions = calendar.searchsorted(pd.DatetimeIndex(signal_dates), side="left") - 1
    valid = signal_dates.notna().to_numpy() & (positions >= window - 1)
    column_positions = wide.columns.get_indexer(stocks.to_numpy())

    values = np.full(len(signal_dates), np.nan)
    rows = np.flatnonzero(valid & (column_positions >= 0))
    if len(rows):
        values[rows] = rolled.to_numpy(dtype=float)[
            positions[rows], column_positions[rows]
        ]
    return pd.Series(values, index=signal_dates.index)


def _lookup_on_day(
    wide: pd.DataFrame,
    calendar: pd.DatetimeIndex,
    dates: pd.Series,
    stocks: pd.Series,
) -> pd.Series:
    """取指定日期（進場日）當天的數值。"""
    positions = calendar.get_indexer(pd.DatetimeIndex(dates))
    column_positions = wide.columns.get_indexer(stocks.to_numpy())

    values = np.full(len(dates), np.nan)
    valid = (positions >= 0) & (column_positions >= 0)
    rows = np.flatnonzero(valid)
    if len(rows):
        values[rows] = wide.to_numpy(dtype=float)[positions[rows], column_positions[rows]]
    return pd.Series(values, index=dates.index)


def _safe_ratio(net: pd.Series, volume: pd.Series) -> pd.Series:
    ratio = net / volume
    ratio = ratio.where(volume > 0)
    return ratio.replace([np.inf, -np.inf], np.nan)


def _require_columns(frame: pd.DataFrame, required: set[str], label: str) -> None:
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"{label}缺少欄位：{sorted(missing)}")
