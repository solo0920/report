"""完整宇宙 ingest 設定測試。"""

from __future__ import annotations

import pandas as pd

from src.config import Config
from src.ingest.finmind import write_data_quality_report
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


def test_full_data_quality_report_uses_full_universe_labels(
    tmp_path, config_factory
) -> None:
    cfg = config_factory({"paths.reports_dir": str(tmp_path / "reports")})
    dates = pd.to_datetime(["2024-01-02", "2024-01-03"])
    tables = {
        "daily_prices": pd.DataFrame(
            {"stock_id": ["2330", "2330"], "date": dates, "close_adj": [100.0, 101.0]}
        ),
        "monthly_revenue": pd.DataFrame(
            {"stock_id": ["2330"], "revenue_month": pd.to_datetime(["2024-01-01"])}
        ),
        "institutional_flows": pd.DataFrame(
            {"stock_id": ["2330"], "date": pd.to_datetime(["2024-01-02"])}
        ),
        "daily_valuation": pd.DataFrame(
            {"stock_id": ["2330"], "date": pd.to_datetime(["2024-01-02"])}
        ),
        "security_master": pd.DataFrame(
            {"stock_id": ["2330"], "delisting_date": [pd.NaT]}
        ),
        "benchmark_index": pd.DataFrame({"date": dates}),
    }
    progress = {"completed": 183, "total": 183, "failed": {}, "skipped": []}

    write_data_quality_report(
        cfg,
        tables,
        progress,
        version="full_v1_dev",
        scope="full",
        universe_total=2218,
    )

    text = (tmp_path / "reports" / "full_v1_dev" / "data_quality.md").read_text(
        encoding="utf-8"
    )
    assert "完整宇宙開發中" in text
    assert "full_universe_candidates.csv" in text
    assert "2,218" in text
    assert "pilot_universe.csv" not in text
