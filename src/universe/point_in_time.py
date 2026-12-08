"""Point-in-time 宇宙過濾（Stage 3）。

候選清單本身不是 point-in-time；此模組只負責「給定 as-of 日期，回傳當時可能存在的股票」。
listing_date 若未知，預設視為已在樣本開始前上市；正式版仍需用第一筆行情／營收補齊。
"""

from __future__ import annotations

import pandas as pd


def universe_as_of(candidates: pd.DataFrame, as_of: str | pd.Timestamp) -> pd.DataFrame:
    """回傳 as-of 當日仍在上市櫃狀態的候選股票。

    輸入：需有 stock_id；listing_date、delisting_date 可為空。
    輸出：原欄位子集，另加 as_of。
    """
    if "stock_id" not in candidates.columns:
        raise ValueError("候選清單缺少 stock_id")
    stamp = pd.Timestamp(as_of).normalize()
    frame = candidates.copy()
    listing = pd.to_datetime(frame.get("listing_date"), errors="coerce")
    delisting = pd.to_datetime(frame.get("delisting_date"), errors="coerce")
    listed = listing.isna() | (listing <= stamp)
    alive = delisting.isna() | (delisting > stamp)
    result = frame.loc[listed & alive].copy()
    result["as_of"] = stamp.strftime("%Y-%m-%d")
    return result.reset_index(drop=True)


def rebalance_dates(start: str, end: str) -> pd.DatetimeIndex:
    """月末再平衡日（僅供 point-in-time 檢查；實際進場仍用次月 11 日後交易日）。"""
    return pd.date_range(start=start, end=end, freq="ME")


def universe_schedule(
    candidates: pd.DataFrame, start: str, end: str
) -> list[dict[str, object]]:
    """對每個月末產生當時的宇宙大小與股票清單。"""
    rows: list[dict[str, object]] = []
    for stamp in rebalance_dates(start, end):
        subset = universe_as_of(candidates, stamp)
        rows.append(
            {
                "as_of": stamp.strftime("%Y-%m-%d"),
                "n": int(len(subset)),
                "stock_ids": subset["stock_id"].astype(str).tolist(),
            }
        )
    return rows
