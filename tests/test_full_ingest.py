"""完整宇宙 ingest 設定測試。"""

from __future__ import annotations

import pandas as pd

from src.config import Config
from src.ingest.finmind import (
    DATASETS,
    _stratified_rest,
    download_universe,
    write_data_quality_report,
)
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


def test_fetch_only_skips_cached_stocks(
    monkeypatch, tmp_path, config_factory
) -> None:
    cfg = config_factory({"data.raw_dir": str(tmp_path / "raw")})
    universe = pd.DataFrame(
        {
            "stock_id": ["1111", "2222"],
            "name": ["A", "B"],
            "industry": ["x", "y"],
            "market": ["twse", "twse"],
            "group": ["current", "current"],
        }
    )
    calls: list[tuple[str, str]] = []

    class FakeClient:
        def __init__(self, _cfg) -> None:
            pass

        def has_complete_cache(self, stock_id: str) -> bool:
            return stock_id == "1111"

        def fetch(self, dataset: str, stock_id: str) -> list[dict]:
            calls.append((dataset, stock_id))
            return [{"ok": 1}]

    monkeypatch.setattr("src.ingest.finmind.FinMindClient", FakeClient)
    collected = download_universe(
        cfg,
        universe,
        progress_path=tmp_path / "progress.json",
        new_only=True,
    )

    assert set(collected) == {"2222"}
    assert {stock_id for _, stock_id in calls} == {"2222"}
    assert len(calls) == len(DATASETS)


def test_merge_table_replaces_only_selected_stocks() -> None:
    from src.ingest.history_maintenance import _merge_table

    existing = pd.DataFrame(
        {
            "stock_id": ["2330", "2330", "2317"],
            "date": pd.to_datetime(["2024-12-30", "2024-12-31", "2024-12-31"]),
            "close": [100.0, 101.0, 200.0],
        }
    )
    fresh = pd.DataFrame(
        {
            "stock_id": ["2330"],
            "date": pd.to_datetime(["2026-12-07"]),
            "close": [1500.0],
        }
    )
    merged = _merge_table(existing, fresh, ["stock_id", "date"], {"2330"})
    assert len(merged) == 2
    assert merged.loc[merged["stock_id"] == "2330", "close"].tolist() == [1500.0]
    assert merged.loc[merged["stock_id"] == "2317", "close"].tolist() == [200.0]


def test_stratified_rest_prefers_underrepresented_strata() -> None:
    rows = []
    for index in range(40):
        rows.append(
            {
                "stock_id": f"{index:04d}",
                "group": "current" if index < 20 else "delisted",
                "industry": "電子" if index % 2 == 0 else "傳產",
            }
        )
    universe = pd.DataFrame(rows)
    cached = set(universe.loc[universe["group"] == "current", "stock_id"].head(10))
    first = _stratified_rest(universe, cached, seed=7)
    second = _stratified_rest(universe, cached, seed=7)
    assert first["stock_id"].tolist() == second["stock_id"].tolist()
    assert not (set(first["stock_id"]) & cached)
    assert set(first["stock_id"]) | cached == set(universe["stock_id"])
    # 前 10 檔應包含目前快取不足的 delisted 與傳產，而不是全部同性質。
    prefix = first.head(10)
    assert (prefix["group"] == "delisted").any()
    assert (prefix["industry"] == "傳產").any()
