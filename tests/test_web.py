"""控制台 API 與執行管理測試。"""

from __future__ import annotations

import sys
import time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.config import PROJECT_ROOT, load_config
from src.web.app import ActionSpec, JobManager, app, pending_config_paths


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


def test_index_serves_shell(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "SURP × Flow" in response.text
    assert "/static/app.js" in response.text


def test_overview_payload(client: TestClient) -> None:
    response = client.get("/api/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["project"]["name"] == "tw-surp-flow"
    assert payload["decisions"]["total"] >= 20
    assert payload["tasks"]["total"] > 0
    actions = {item["key"]: item for item in payload["actions"]}
    assert actions["tests"]["available"] is True
    assert "ingest" in actions
    assert "main" in actions


def test_config_payload(client: TestClient) -> None:
    response = client.get("/api/config")
    assert response.status_code == 200
    payload = response.json()
    assert "robustness" in payload["raw"]
    assert payload["raw"]["surp"]["sigma_floor"] == 0.10
    assert payload["pending"] == pending_config_paths(load_config())


def test_questions_payload(client: TestClient) -> None:
    response = client.get("/api/questions")
    assert response.status_code == 200
    payload = response.json()
    assert payload["items"]
    assert payload["counts"]["total"] == len(payload["items"])
    q1 = next(item for item in payload["items"] if item["id"] == "Q1")
    assert q1["status"] == "RESOLVED"


def test_tasks_payload(client: TestClient) -> None:
    response = client.get("/api/tasks")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] > 0
    assert payload["done"] >= 1
    assert any(section["items"] for section in payload["sections"])


def test_docs_payload_and_traversal(client: TestClient) -> None:
    index = client.get("/api/docs")
    assert index.status_code == 200
    assert {item["key"] for item in index.json()["items"]} >= {"spec", "tasks", "agents", "questions"}
    spec = client.get("/api/docs/spec")
    assert spec.status_code == 200
    assert "<h1" in spec.json()["html"]
    assert client.get("/api/docs/%2e%2e%2fetc%2fpasswd").status_code == 404


def test_research_payload(client: TestClient) -> None:
    response = client.get("/api/research")
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload["available"], bool)
    if payload["available"]:
        assert "headline" in payload["summary"]
        assert payload["report_html"]
        assert payload["version"]
        assert payload["versions"]
        assert payload["frozen"] is True


def test_versions_and_universe_payload(client: TestClient) -> None:
    versions = client.get("/api/versions").json()
    assert versions["default"] == "pilot_v0"
    assert any(item["version"] == "pilot_v0" and item["frozen"] for item in versions["items"])

    response = client.get("/api/universe?version=pilot_v0")
    assert response.status_code == 200
    payload = response.json()
    assert payload["version"] == "pilot_v0"
    assert payload["meta"]["universe"] == 97
    assert payload["meta"]["current"] == 84
    assert payload["meta"]["delisted"] == 13
    assert len(payload["rows"]) == 97
    assert {"stock_id", "selection_reason", "selected_as_of", "q5_months", "q5_contribution"} <= set(
        payload["rows"][0]
    )
    assert payload["meta"]["q5_contribution_sum"] == pytest.approx(
        payload["meta"]["q5_contribution_total"], abs=1e-6
    )
    assert client.get("/api/universe?version=does_not_exist").status_code == 404


def test_pilot_universe_metadata_complete() -> None:
    frame = pd.read_csv(
        PROJECT_ROOT / "config" / "pilot_universe.csv",
        dtype={"stock_id": "string", "selected_as_of": "string"},
    )
    assert len(frame) == 97
    assert frame["selection_reason"].notna().all()
    assert frame["selected_as_of"].nunique() == 1
    assert set(frame["selection_reason"]) == {
        "industry_top2",
        "mktcap_top30",
        "random_mid",
        "delisted",
    }
    assert (frame["group"] == "current").sum() == 84
    assert (frame["group"] == "delisted").sum() == 13


def test_unknown_action_is_rejected(client: TestClient) -> None:
    response = client.post("/api/runs", json={"action": "rm -rf /"})
    assert response.status_code == 404


def test_job_manager_runs_echo(tmp_path) -> None:
    manager = JobManager(tmp_path)
    spec = ActionSpec(
        key="echo",
        label="Echo",
        description="test",
        command=(sys.executable, "-c", "print('hello-console')"),
        group="test",
    )
    job = manager.start(spec)
    deadline = time.time() + 10
    snapshot = job.snapshot(include_output=True)
    while time.time() < deadline:
        snapshot = job.snapshot(include_output=True)
        if snapshot["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.05)
    assert snapshot["status"] == "succeeded"
    assert "hello-console" in snapshot["output"]
