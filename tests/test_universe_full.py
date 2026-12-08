"""完整宇宙候選清單測試。"""

from __future__ import annotations

import pandas as pd

from src.universe.full import build_full_candidates


def test_build_full_candidates_filters_and_merges() -> None:
    info = [
        {
            "stock_id": "2330",
            "stock_name": "台積電",
            "industry_category": "半導體業",
            "type": "twse",
            "date": "2026-12-08",
        },
        {
            "stock_id": "2330",
            "stock_name": "台積電",
            "industry_category": "電子工業",
            "type": "twse",
            "date": "2025-01-01",
        },
        {
            "stock_id": "0050",
            "stock_name": "元大台灣50",
            "industry_category": "ETF",
            "type": "twse",
            "date": "2026-12-08",
        },
        {
            "stock_id": "5481",
            "stock_name": "新華",
            "industry_category": "電子",
            "type": "tpex",
            "date": "2026-12-08",
        },
        {
            "stock_id": "9999",
            "stock_name": "測試",
            "industry_category": "測試",
            "type": "emerging",
            "date": "2026-12-08",
        },
    ]
    delisted = [
        {"stock_id": "1724", "stock_name": "台硝", "date": "2021-10-26"},
        {"stock_id": "1111", "stock_name": "太早下市", "date": "2000-01-01"},
        {"stock_id": "0051", "stock_name": "ETF", "date": "2020-01-01"},
    ]
    frame = build_full_candidates(info, delisted, start_date="2013-01-01")
    assert set(frame["stock_id"]) == {"2330", "5481", "1724"}
    row = frame.loc[frame["stock_id"] == "2330"].iloc[0]
    assert row["industry"] == "半導體業"
    assert row["status"] == "current"
    assert pd.isna(row["delisting_date"])
    old = frame.loc[frame["stock_id"] == "1724"].iloc[0]
    assert old["status"] == "delisted"
    assert old["delisting_date"] == "2021-10-26"
