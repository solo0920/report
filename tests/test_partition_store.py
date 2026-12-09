"""Parquet base + current 儲存層測試。"""

from __future__ import annotations

import pandas as pd
import pyarrow.parquet as pq

from src.data import partition_store


def test_base_current_split_and_compression(tmp_path, monkeypatch) -> None:
    source = tmp_path / "clean_full"
    source.mkdir()
    frame = pd.DataFrame(
        {
            "stock_id": ["2330", "2330", "2330", "2330"],
            "date": pd.to_datetime(["2024-11-29", "2024-12-02", "2025-01-02", "2025-01-03"]),
            "close_adj": [100.0, 101.0, 102.0, 103.0],
        }
    )
    frame.to_parquet(source / "daily_prices.parquet", index=False)
    monkeypatch.setattr(partition_store, "_sources", lambda: [source])

    root = tmp_path / "parquet"
    summary = partition_store.sync(root=root, now="2025-01-15")
    assert summary["current_month"] == "2025-01"
    detail = summary["datasets"]["daily_prices"]
    assert detail["base_rows"] == 2
    assert detail["current_rows"] == 2

    base = pq.ParquetFile(root / "daily_prices" / "base.parquet")
    current = pq.ParquetFile(root / "daily_prices" / "current.parquet")
    assert base.metadata.row_group(0).column(0).compression == "ZSTD"
    assert current.metadata.row_group(0).column(0).compression == "SNAPPY"
