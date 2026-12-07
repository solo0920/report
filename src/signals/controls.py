"""事件層控制變數：動能、反轉、價值、流動性。

所有變數只使用訊號日之前已完成的交易日資料（Point-in-time）。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Config
from src.signals.dates import trading_days_from_prices


def attach_controls(
    events: pd.DataFrame,
    prices: pd.DataFrame,
    valuation: pd.DataFrame,
    cfg: Config,
) -> pd.DataFrame:
    """替每筆事件加上控制變數。

    輸入：
      - `events`：需有 stock_id、signal_date。
      - `prices`：含 stock_id、date、close_adj、turnover_twd。
      - `valuation`：含 stock_id、date、pbr。
    輸出：原表加上 adv60_twd、log_adv60、momentum_12_1、reversal_1m、pbr、
          book_to_price。

    時點：以訊號日前最後一個已完成交易日為準；動能與反轉使用該日以前的還原收盤價。
    """
    required = {"stock_id", "signal_date"}
    missing = required.difference(events.columns)
    if missing:
        raise ValueError(f"事件表缺少欄位：{sorted(missing)}")
    _require_columns(prices, {"stock_id", "date", "close_adj", "turnover_twd"}, "日行情")
    _require_columns(valuation, {"stock_id", "date", "pbr"}, "估值資料")

    calendar = trading_days_from_prices(prices)
    price_data = prices.assign(date=pd.to_datetime(prices["date"]).dt.normalize())
    close = (
        price_data.pivot_table(index="date", columns="stock_id", values="close_adj", aggfunc="last")
        .reindex(calendar)
    )
    turnover = (
        price_data.pivot_table(index="date", columns="stock_id", values="turnover_twd", aggfunc="sum")
        .reindex(calendar)
    )

    adv_window = int(cfg.require("liquidity.adv_window_days"))
    adv = turnover.rolling(adv_window, min_periods=adv_window).mean()
    pbr_wide = (
        valuation.assign(date=pd.to_datetime(valuation["date"]).dt.normalize())
        .pivot_table(index="date", columns="stock_id", values="pbr", aggfunc="last")
        .reindex(calendar)
        .ffill()
    )

    signal = pd.to_datetime(events["signal_date"])
    positions = calendar.searchsorted(pd.DatetimeIndex(signal), side="left") - 1
    stock_positions = close.columns.get_indexer(events["stock_id"].to_numpy())
    base_valid = signal.notna().to_numpy() & (positions >= 0) & (stock_positions >= 0)

    result = events.copy()
    result["adv60_twd"] = _lookup(adv, positions, stock_positions, base_valid)
    result["log_adv60"] = np.log1p(result["adv60_twd"].clip(lower=0.0))

    close_now = _lookup(close, positions, stock_positions, base_valid)
    close_21 = _lookup(close, positions - 21, stock_positions, base_valid & (positions >= 21))
    close_252 = _lookup(close, positions - 252, stock_positions, base_valid & (positions >= 252))
    result["reversal_1m"] = close_now / close_21 - 1.0
    result["momentum_12_1"] = close_21 / close_252 - 1.0

    pbr_positions = pbr_wide.columns.get_indexer(events["stock_id"].to_numpy())
    result["pbr"] = _lookup(pbr_wide, positions, pbr_positions, base_valid)
    result["book_to_price"] = np.where(
        result["pbr"] > 0, 1.0 / result["pbr"], np.nan
    )
    return result


def _lookup(
    wide: pd.DataFrame,
    positions: np.ndarray,
    stock_positions: np.ndarray,
    valid: np.ndarray,
) -> np.ndarray:
    values = np.full(len(positions), np.nan)
    rows = np.flatnonzero(
        valid & (positions >= 0) & (stock_positions >= 0) & (stock_positions < wide.shape[1])
    )
    if len(rows):
        values[rows] = wide.to_numpy(dtype=float)[positions[rows], stock_positions[rows]]
    return values


def _require_columns(frame: pd.DataFrame, required: set[str], label: str) -> None:
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"{label}缺少欄位：{sorted(missing)}")
