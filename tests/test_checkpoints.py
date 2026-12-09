"""資料檢查點設定測試。"""

from __future__ import annotations

import pytest

from src.config import PROJECT_ROOT
from src.data.checkpoints import status


def test_checkpoint_config_and_next() -> None:
    if not (PROJECT_ROOT / "data" / "clean_full" / "security_master.parquet").is_file():
        pytest.skip("本機沒有 clean_full")
    result = status()
    assert result["checkpoints"] == [500, 1000, 2218]
    assert result["current"] > 0
    assert result["next"] in {500, 1000, 2218, None}
