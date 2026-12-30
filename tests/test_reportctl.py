"""reportctl 狀態契約測試（menu bar app 依賴的 JSON schema）。"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from scripts import reportctl


def _service(phase: str = "healthy", **overrides):
    payload = {
        "state": "running" if phase != "stopped" else "stopped",
        "phase": phase,
        "port": 8787,
        "pid": 123 if phase != "stopped" else None,
        "uptime": "00:10" if phase != "stopped" else None,
        "uptime_seconds": 10 if phase != "stopped" else None,
        "healthy": phase == "healthy",
        "health_detail": None,
        "installed": True,
        "loaded": False,
        "mode": "script",
        "login_enabled": True,
        "last_exit_code": None,
        "runs": None,
        "log_file": "/tmp/console.log",
    }
    payload.update(overrides)
    return payload


def _pipeline(status: str = "succeeded", **overrides):
    payload = {
        "state": status,
        "phase": "healthy" if status == "succeeded" else "processing",
        "pipeline": "fetch_full",
        "status": status,
        "run_id": "run-1",
        "current_step": None,
        "started_at": "2026-12-12T09:00:00+08:00",
        "ended_at": "2026-12-12T09:01:00+08:00",
        "age_seconds": 60,
        "recent_failures": 0,
    }
    payload.update(overrides)
    return payload


def _data(phase: str = "healthy", **overrides):
    payload = {
        "state": "ready",
        "phase": phase,
        "last_modified": "2026-12-12T09:00:00+08:00",
        "age_hours": 0.5,
        "stale": phase == "stale",
        "stale_after_hours": 48.0,
        "files_present": 5,
        "files_total": 5,
        "missing": [],
    }
    payload.update(overrides)
    return payload


def _bundle(ready: bool = True, **overrides):
    payload = {
        "ready": ready,
        "version": "pilot_v1_method",
        "path": "reports/demo/pilot_v1_method",
        "files": 22,
        "generated_at": "2026-12-11T18:02:39+08:00",
        "data_as_of": "2024-12-31",
        "error": None if ready else "missing",
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def patched_status(monkeypatch):
    def install(
        *,
        web_phase: str = "healthy",
        demo_phase: str = "stopped",
        pipeline_status: str = "succeeded",
        data_phase: str = "healthy",
        bundle_ready: bool = True,
    ):
        monkeypatch.setattr(reportctl, "_ports", lambda: (8787, 8788))
        monkeypatch.setattr(
            reportctl, "_web_status", lambda port: _service(web_phase, port=port)
        )
        monkeypatch.setattr(
            reportctl, "_demo_status", lambda port: _service(demo_phase, port=port)
        )
        monkeypatch.setattr(
            reportctl,
            "_pipeline_status",
            lambda: _pipeline(pipeline_status),
        )
        monkeypatch.setattr(reportctl, "_data_status", lambda: _data(data_phase))
        monkeypatch.setattr(
            reportctl,
            "_bundle_status",
            lambda: _bundle(bundle_ready),
        )
        monkeypatch.setattr(reportctl, "_last_error", lambda: (None, None))

    return install


def test_phase_for_startup_window() -> None:
    assert (
        reportctl._phase_for(
            healthy=False, running=True, uptime_seconds=5, startup_window=120
        )
        == "starting"
    )
    assert (
        reportctl._phase_for(
            healthy=False, running=True, uptime_seconds=500, startup_window=120
        )
        == "unhealthy"
    )
    assert (
        reportctl._phase_for(
            healthy=True, running=True, uptime_seconds=500, startup_window=120
        )
        == "healthy"
    )
    assert (
        reportctl._phase_for(
            healthy=False, running=False, uptime_seconds=None, startup_window=120
        )
        == "stopped"
    )


def test_status_schema_and_overall_ok(patched_status) -> None:
    patched_status()

    status = reportctl.collect_status()

    assert status["schema_version"] == "1.0"
    assert status["overall"] == "ok"
    for key in ("web", "demo", "pipeline", "data", "bundle"):
        assert key in status
    assert status["web"]["phase"] == "healthy"
    assert status["demo"]["phase"] == "stopped"
    assert status["pipeline"]["state"] == "succeeded"
    assert status["bundle"]["ready"] is True


def test_overall_starting_when_web_starting(patched_status) -> None:
    patched_status(web_phase="starting")
    assert reportctl.collect_status()["overall"] == "starting"


def test_overall_down_when_web_stopped(patched_status) -> None:
    patched_status(web_phase="stopped")
    assert reportctl.collect_status()["overall"] == "down"


def test_overall_degraded_for_stale_data(patched_status) -> None:
    patched_status(data_phase="stale")
    assert reportctl.collect_status()["overall"] == "degraded"


def test_overall_degraded_for_failed_pipeline(patched_status) -> None:
    patched_status(pipeline_status="failed")
    assert reportctl.collect_status()["overall"] == "degraded"


def test_overall_degraded_for_broken_bundle(patched_status) -> None:
    patched_status(bundle_ready=False)
    assert reportctl.collect_status()["overall"] == "degraded"


def test_redact_removes_credentials() -> None:
    text = (
        "token=abc123 password:hunter2 "
        "postgresql://user:pass@localhost/db "
        "Authorization: Bearer xyz"
    )
    redacted = reportctl._redact(text)

    assert "abc123" not in redacted
    assert "hunter2" not in redacted
    assert "user:pass" not in redacted
    assert "Bearer xyz" not in redacted
    assert "<redacted" in redacted


def test_demo_environment_drops_credentials(monkeypatch) -> None:
    monkeypatch.setenv("FINMIND_TOKEN", "secret")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "secret")
    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("HOME", "/Users/test")

    environment = reportctl._demo_environment()

    assert "FINMIND_TOKEN" not in environment
    assert "GOOGLE_OAUTH_CLIENT_SECRET" not in environment
    assert "OPENAI_API_KEY" not in environment
    assert environment["PATH"] == "/usr/bin:/bin"
    assert environment["HOME"] == "/Users/test"


def test_uptime_seconds() -> None:
    assert reportctl._uptime_seconds("05:07") == 307
    assert reportctl._uptime_seconds("01:05:07") == 3907
    assert reportctl._uptime_seconds("2-01:05:07") == 2 * 86400 + 3907
    assert reportctl._uptime_seconds(None) is None


def test_pipeline_status_merges_run_json(tmp_path, monkeypatch) -> None:
    run_id = "20261212T090500+0800-fetch_full-cbd515"
    run_dir = tmp_path / "executions" / run_id
    run_dir.mkdir(parents=True)
    started = datetime.now(UTC) - timedelta(minutes=10)
    ended = started + timedelta(minutes=5)
    (tmp_path / "executions" / "current.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "pipeline": "fetch_full",
                "status": "succeeded",
                "current_step": None,
                "started_at": started.isoformat(),
            }
        ),
        encoding="utf-8",
    )
    (run_dir / "run.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "pipeline": "fetch_full",
                "status": "succeeded",
                "started_at": started.isoformat(),
                "ended_at": ended.isoformat(),
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(reportctl, "RUN_DIR", tmp_path)

    status = reportctl._pipeline_status()

    assert status["ended_at"] == ended.isoformat()
    assert status["age_seconds"] is not None
    assert status["age_seconds"] >= 5 * 60


def test_bundle_status_requires_all_manifest_files(tmp_path, monkeypatch) -> None:
    bundle = tmp_path / "reports" / "demo" / "pilot_v1_method"
    bundle.mkdir(parents=True)
    (bundle / "headline.json").write_text("{}", encoding="utf-8")
    (bundle / "MANIFEST.json").write_text(
        json.dumps(
            {
                "version": "pilot_v1_method",
                "n_files": 2,
                "generated_at": "2026-12-11T18:02:39+08:00",
                "files": {"headline.json": "hash", "missing.json": "hash"},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(reportctl, "ROOT", tmp_path)
    monkeypatch.setattr(
        reportctl,
        "_demo_config",
        lambda: {"bundle_root": "reports/demo", "bundle_version": "pilot_v1_method"},
    )

    status = reportctl._bundle_status()

    assert status["ready"] is False
    assert "缺少" in status["error"]


def test_bundle_status_detects_hash_mismatch(tmp_path, monkeypatch) -> None:
    bundle = tmp_path / "reports" / "demo" / "pilot_v1_method"
    bundle.mkdir(parents=True)
    (bundle / "headline.json").write_text("{}", encoding="utf-8")
    (bundle / "MANIFEST.json").write_text(
        json.dumps(
            {
                "version": "pilot_v1_method",
                "n_files": 1,
                "files": {"headline.json": "not-the-real-hash"},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(reportctl, "ROOT", tmp_path)
    monkeypatch.setattr(
        reportctl,
        "_demo_config",
        lambda: {"bundle_root": "reports/demo", "bundle_version": "pilot_v1_method"},
    )

    status = reportctl._bundle_status()

    assert status["ready"] is False
    assert "雜湊不符" in status["error"]


def test_cli_status_json(patched_status, capsys) -> None:
    patched_status()

    assert reportctl.main(["status", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["overall"] == "ok"
