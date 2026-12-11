"""P1 tests: frozen report bundle and semantic diff."""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest

from src.report.diff import diff_reports, render_markdown
from src.report.stock_bundle import freeze_report
from src.report.stock_report import Metric, ReportSection, StockReport


def _report(*, report_id: str = "a" * 64, value: str = "10.0") -> StockReport:
    return StockReport(
        stock_id="2330",
        name="台積電",
        industry="半導體業",
        market="上市",
        group="現行",
        title="2330 台積電 個股研究報告",
        generated_at="2026-12-11 15:00 +0800",
        data_as_of="2026-12-09",
        version="test",
        sections=[
            ReportSection(
                id="summary",
                title="執行摘要",
                metrics=[Metric("最新可得淨利率（TTM）", value, "TTM 至 2026-09-30")],
            )
        ],
        source_note="test source",
        disclaimer="test disclaimer",
        report_id=report_id,
        config_hash="config-a",
        git_commit="abc1234",
        input_hashes={"prices": "p1"},
        holdout_policy_sha256="h1",
        dataset_as_of={"price": "2026-12-09", "financials": "2026-09-30"},
        stale_datasets=[],
        freshness_as_of="2026-12-11",
    )


def test_freeze_report_writes_manifest_and_refuses_overwrite(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    manifest = freeze_report(_report(), bundle)
    assert (bundle / "report.pdf").is_file()
    assert (bundle / "report.json").is_file()
    assert (bundle / "report.md").is_file()
    assert (bundle / "one_pager.pdf").is_file()
    assert (bundle / "one_pager.md").is_file()
    assert (bundle / "report_run.json").is_file()
    assert manifest["n_files"] == 6
    with pymupdf.open(bundle / "one_pager.pdf") as document:
        assert document.page_count == 1
        assert "台積電" in document[0].get_text()
    assert manifest["report_id"] == "a" * 64
    run = json.loads((bundle / "report_run.json").read_text(encoding="utf-8"))
    assert run["dataset_as_of"]["financials"] == "2026-09-30"
    with pytest.raises(FileExistsError):
        freeze_report(_report(), bundle)


def test_freeze_report_rejects_dirty_tree_unless_allowed(tmp_path: Path) -> None:
    report = _report()
    report.git_dirty = True
    with pytest.raises(ValueError, match="未提交變更"):
        freeze_report(report, tmp_path / "rejected")
    manifest = freeze_report(report, tmp_path / "allowed", allow_dirty=True)
    assert manifest["dirty_override"] is True


def test_diff_classifies_method_data_and_metric_changes() -> None:
    old = {
        "report_id": "a" * 64,
        "schema_version": 1,
        "version": "test",
        "config_hash": "config-a",
        "git_commit": "abc1234",
        "holdout_policy_sha256": "h1",
        "data_as_of": "2026-12-09",
        "dataset_as_of": {"financials": "2026-09-30"},
        "input_hashes": {"prices": "p1"},
        "stale_datasets": [],
        "sections": [
            {
                "id": "summary",
                "title": "執行摘要",
                "metrics": [{"label": "最新可得淨利率（TTM）", "value": "10.0"}],
            }
        ],
    }
    new = json.loads(json.dumps(old))
    new["report_id"] = "b" * 64
    new["config_hash"] = "config-b"
    new["dataset_as_of"]["financials"] = "2026-12-31"
    new["sections"][0]["metrics"][0]["value"] = "11.0"

    payload = diff_reports(old, new)
    kinds = {item["kind"] for item in payload["changes"]}
    assert payload["data_changed"] is True
    assert payload["method_changed"] is True
    assert {"data", "method", "metric"} <= kinds
    markdown = render_markdown(payload)
    assert "方法變更" in markdown
    assert "指標變更" in markdown
