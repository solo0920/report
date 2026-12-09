"""資料快照 manifest 測試。"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.data.snapshot import freeze


def _write_clean(path: Path) -> None:
    path.mkdir(parents=True)
    pd.DataFrame(
        {
            "stock_id": ["1101", "2330"],
            "date": pd.to_datetime(["2024-01-02", "2024-01-02"]),
            "close_adj": [1.0, 2.0],
        }
    ).to_parquet(path / "daily_prices.parquet")
    pd.DataFrame(
        {
            "stock_id": ["1101", "2330"],
            "name": ["a", "b"],
            "market": ["twse", "twse"],
            "listing_date": pd.to_datetime(["2011-01-03", "2011-01-03"]),
            "delisting_date": [pd.NaT, pd.NaT],
        }
    ).to_parquet(path / "security_master.parquet")


def test_freeze_writes_manifest_and_files(tmp_path: Path) -> None:
    clean = tmp_path / "clean"
    _write_clean(clean)
    output = tmp_path / "snapshots"
    manifest = freeze(
        clean,
        label="test",
        status="incomplete",
        note="unit test",
        output_root=output,
    )
    target = output / manifest["snapshot_id"]
    assert (target / "manifest.json").is_file()
    assert (target / "daily_prices.parquet").is_file()
    assert manifest["status"] == "incomplete"
    assert manifest["frozen"] is True
    assert manifest["data_hash"]
    payload = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    assert payload["snapshot_id"] == manifest["snapshot_id"]
    assert payload["coverage"]["clean_full_stocks"] == 2
