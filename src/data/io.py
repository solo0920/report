"""Small data-IO helpers shared by ingest and holdout writers."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd


def atomic_to_parquet(frame: pd.DataFrame, path: Path, **kwargs: Any) -> None:
    """Write parquet through a temp file and atomically replace the target.

    Readers see either the previous complete file or the new complete file,
    never a partially written parquet.  This matters because the hourly ingest
    can run while tests or the local console are reading the same table.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.tmp")
    frame.to_parquet(tmp, index=False, **kwargs)
    os.replace(tmp, target)
