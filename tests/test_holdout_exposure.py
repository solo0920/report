"""Holdout exposure log exists and records the pre-log exposure honestly."""

from __future__ import annotations

import json

from src.config import PROJECT_ROOT


def test_exposure_log_backfills_2026_12_10() -> None:
    path = PROJECT_ROOT / "reports" / "holdout" / "exposure_log.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    entry = payload["entries"][0]
    assert entry["exposed_at"] == "2026-12-10"
    assert entry["backfilled"] is True
    assert entry["surface"] == "stock_report_pdf"
    assert any("2025-2026" in item for item in entry["scope"])
    assert entry["post_exposure_changes"] == []
