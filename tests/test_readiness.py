"""model_ready 量化門檻測試。"""

from __future__ import annotations

import pytest

from src.config import PROJECT_ROOT
from src.data.readiness import evaluate
from src.data.snapshot import latest_manifest


def test_current_snapshot_is_not_model_ready() -> None:
    manifest = latest_manifest()
    if not manifest:
        pytest.skip("本機沒有 snapshot")
    report = PROJECT_ROOT / "reports" / "risk_v1_snapshot_306_complete" / "summary.json"
    if not report.is_file():
        pytest.skip("本機沒有 complete snapshot 報告")
    result = evaluate(snapshot_id=manifest["snapshot_id"], report=str(report.relative_to(PROJECT_ROOT)))
    assert result["model_ready"] is False
    assert result["data_ready"] is False
    assert result["model_validated"] is False
    ids = {item["id"] for item in result["checks"]}
    assert {item["id"] for item in result["data_checks"]} == {
        "snapshot_complete",
        "gap_affected_stock_month_ratio",
        "missing_shares_stock_ratio",
        "industry_share_gap_pp",
    }
    assert {item["id"] for item in result["model_checks"]} == {
        "validation_bias",
        "holdout_unused",
    }
    assert "gap_affected_stock_month_ratio" in ids
    assert "missing_shares_stock_ratio" in ids
    assert "industry_share_gap_pp" in ids
    assert "validation_bias" in ids
    assert result["missing_shares"]["delisted"] >= 0
