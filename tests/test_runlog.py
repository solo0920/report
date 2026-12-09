"""執行紀錄 run／step 測試。"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.obs import runlog


def test_runlog_records_steps_and_api_metrics(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(runlog, "EXECUTIONS", tmp_path / "executions")
    monkeypatch.setattr(runlog, "INDEX_PATH", tmp_path / "executions" / "index.jsonl")
    monkeypatch.setattr(runlog, "CURRENT_PATH", tmp_path / "executions" / "current.json")
    with runlog.run("test_pipeline", trigger="manual") as logger:
        with logger.step("fetch", "fetch"):
            runlog.record_api(duration_ms=120, status=200)
            runlog.record_api(duration_ms=0, status=200, cache_hit=True)
            runlog.record_wait("retry", 30)
        logger.finish(counts={"rows": 10})
    rows = runlog.load_index()
    assert len(rows) == 1
    assert rows[0]["pipeline"] == "test_pipeline"
    assert rows[0]["counts"]["rows"] == 10
    assert rows[0]["api_calls"] == 1
    assert rows[0]["cache_hits"] == 1
    assert rows[0]["api_wait_ms"] == 120
    steps = runlog.load_steps(rows[0]["run_id"])
    assert steps[0]["step"] == "fetch"
    assert steps[0]["api_calls"] == 1
    assert steps[0]["retry_wait_ms"] == 30


def test_runlog_marks_failure(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(runlog, "EXECUTIONS", tmp_path / "executions")
    monkeypatch.setattr(runlog, "INDEX_PATH", tmp_path / "executions" / "index.jsonl")
    monkeypatch.setattr(runlog, "CURRENT_PATH", tmp_path / "executions" / "current.json")
    with pytest.raises(RuntimeError):
        with runlog.run("test_pipeline"):
            raise RuntimeError("boom")
    rows = runlog.load_index()
    assert rows[0]["status"] == "failed"
    assert rows[0]["error_type"] == "RuntimeError"
