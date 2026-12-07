"""股票宇宙建構。

硬性規則：宇宙必須包含歷史下市櫃股票；任何以「目前仍上市」為條件的篩選都是 bug
（AGENTS.md 規則 3）。
"""

from __future__ import annotations

import pandas as pd


def eligible_universe(master: pd.DataFrame, as_of: str | pd.Timestamp) -> pd.DataFrame:
    """回傳 `as_of` 當日可交易的股票清單（含之後才下市者）。

    輸入：`master` 需有 stock_id、listing_date、delisting_date；
          `delisting_date` 為下市日（當日起不可交易），null 表示仍上市。
    輸出：`as_of` 當日已上市且尚未下市的所有股票，不篩選「目前仍上市」。

    Point-in-time：只使用 `as_of` 當天已知的上市狀態；下市日期雖然是未來資訊，
    但僅用於判斷「當天是否仍可交易」，不會把未來股票納入過去宇宙。
    """
    required = {"stock_id", "listing_date", "delisting_date"}
    missing = required.difference(master.columns)
    if missing:
        raise ValueError(f"security_master 缺少欄位：{sorted(missing)}")

    timestamp = pd.Timestamp(as_of)
    listing = pd.to_datetime(master["listing_date"])
    delisting = pd.to_datetime(master["delisting_date"])

    listed = listing <= timestamp
    not_delisted = delisting.isna() | (delisting > timestamp)
    return master.loc[listed & not_delisted].copy()

    # 注意：不得改用 `master[master["delisting_date"].isna()]`（生存者偏誤）。
