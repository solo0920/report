"""價格資料品質檢查（除權息還原連續性）。"""

from __future__ import annotations

import pandas as pd


def flag_abnormal_returns(prices: pd.DataFrame, max_abs_return: float) -> pd.DataFrame:
    """以還原收盤價計算日報酬，回傳超過門檻的列。

    輸入：`prices` 需有 stock_id、date、close_adj；`max_abs_return` 來自
          `data_quality.max_abs_daily_return`（台股漲跌幅限制 ±10%，預設門檻 11%）。
    輸出：欄位 stock_id、date、close_adj、ret；不含每檔股票第一筆（無前值）。
    用途：還原價若有未處理的除權息，會出現遠超漲跌幅限制的跳空。
    """
    required = {"stock_id", "date", "close_adj"}
    missing = required.difference(prices.columns)
    if missing:
        raise ValueError(f"daily_prices 缺少欄位：{sorted(missing)}")
    if max_abs_return <= 0:
        raise ValueError("max_abs_return 必須為正數")

    ordered = prices.sort_values(["stock_id", "date"]).copy()
    returns = ordered.groupby("stock_id", sort=False)["close_adj"].pct_change(fill_method=None)
    flagged = ordered.assign(ret=returns)
    flagged = flagged.loc[flagged["ret"].abs() > max_abs_return]
    return flagged.loc[:, ["stock_id", "date", "close_adj", "ret"]].reset_index(drop=True)
