"""Atomic parquet writes prevent readers seeing a partial file."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.data.io import atomic_to_parquet


def test_atomic_to_parquet_replaces_complete_file(tmp_path: Path) -> None:
    path = tmp_path / "table.parquet"
    atomic_to_parquet(pd.DataFrame({"a": [1, 2]}), path)
    assert pd.read_parquet(path)["a"].tolist() == [1, 2]
    atomic_to_parquet(pd.DataFrame({"a": [3]}), path)
    assert pd.read_parquet(path)["a"].tolist() == [3]
    assert not (tmp_path / ".table.parquet.tmp").exists()
