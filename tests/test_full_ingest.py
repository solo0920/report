"""完整宇宙 ingest 設定測試。"""

from __future__ import annotations

from src.config import Config
from src.ingest.full_universe import full_config, load_full_candidates


def test_full_candidates_load(base_config: Config) -> None:
    frame = load_full_candidates(base_config)
    assert len(frame) >= 2000
    assert set(frame["group"]) <= {"current", "delisted"}
    assert frame["stock_id"].is_unique
    assert (frame["group"] == "delisted").sum() > 0


def test_full_config_uses_separate_paths(base_config: Config) -> None:
    cfg = full_config(base_config)
    assert str(cfg.get("paths.clean_dir")) == "data/clean_full"
    assert str(cfg.get("paths.feature_dir")) == "data/features_full"
    assert cfg.get("data.universe_file") == base_config.get("data.universe_file")
