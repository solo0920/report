"""輕量執行紀錄：run／step 兩層，JSONL 儲存。

設計原則：
- 不引入 Airflow；每個 Python 入口建立一個 run。
- API 次數、等待、錯誤只彙總在 step，不保存每一次 API 明細。
- 檔案格式可被人直接讀取，也可由 Pipeline 頁查詢。
"""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.config import PROJECT_ROOT

EXECUTIONS = PROJECT_ROOT / ".run" / "executions"
INDEX_PATH = EXECUTIONS / "index.jsonl"
CURRENT_PATH = EXECUTIONS / "current.json"
SCHEMA_VERSION = 1


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _config_hash() -> str:
    import hashlib

    path = PROJECT_ROOT / "config" / "main.yaml"
    if not path.is_file():
        return "unknown"
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass
class StepMetrics:
    api_calls: int = 0
    api_errors: int = 0
    api_wait_ms: int = 0
    rate_limit_hits: int = 0
    rate_limit_wait_ms: int = 0
    retry_wait_ms: int = 0
    cache_hits: int = 0


@dataclass
class Step:
    name: str
    stage: str
    started_at: str = field(default_factory=_now)
    started_monotonic: float = field(default_factory=time.monotonic)
    metrics: StepMetrics = field(default_factory=StepMetrics)
    metadata: dict[str, Any] = field(default_factory=dict)


class RunLogger:
    """建立並維護一個 run。"""

    def __init__(
        self,
        pipeline: str,
        *,
        trigger: str = "manual",
        parent_run_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        now = datetime.now().astimezone()
        self.run_id = (
            f"{now:%Y%m%dT%H%M%S}{now:%z}-{pipeline}-{uuid.uuid4().hex[:6]}"
        )
        self.pipeline = pipeline
        self.trigger = trigger
        self.parent_run_id = parent_run_id
        self.metadata = metadata or {}
        self.started_at = _now()
        self.started_monotonic = time.monotonic()
        self.run_dir = EXECUTIONS / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.steps_path = self.run_dir / "steps.jsonl"
        self.steps_path.touch()
        self._steps: list[Step] = []
        self._current: Step | None = None
        self._finished = False
        self._write_run(status="running", current_step=None)
        self._write_current(status="running", current_step=None)
        os.environ["SURP_RUN_ID"] = self.run_id

    def _run_payload(self, *, status: str, current_step: str | None) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id,
            "pipeline": self.pipeline,
            "trigger": self.trigger,
            "parent_run_id": self.parent_run_id,
            "status": status,
            "started_at": self.started_at,
            "ended_at": None,
            "duration_ms": None,
            "current_step": current_step,
            "pid": os.getpid(),
            "git_commit": _git_commit(),
            "config_hash": _config_hash(),
            "metadata": self.metadata,
        }

    def _write_run(self, *, status: str, current_step: str | None) -> None:
        (self.run_dir / "run.json").write_text(
            json.dumps(
                self._run_payload(status=status, current_step=current_step),
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def _write_current(self, *, status: str, current_step: str | None) -> None:
        CURRENT_PATH.parent.mkdir(parents=True, exist_ok=True)
        CURRENT_PATH.write_text(
            json.dumps(
                {
                    "run_id": self.run_id,
                    "pipeline": self.pipeline,
                    "status": status,
                    "current_step": current_step,
                    "started_at": self.started_at,
                    "updated_at": _now(),
                    "pid": os.getpid(),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    @contextmanager
    def step(self, name: str, stage: str, **metadata: Any) -> Iterator[Step]:
        """建立一個 step；例外會記錄為 failed 後重新拋出。"""
        step = Step(name=name, stage=stage, metadata=metadata)
        self._steps.append(step)
        self._current = step
        self._write_run(status="running", current_step=name)
        self._write_current(status="running", current_step=name)
        error: BaseException | None = None
        try:
            yield step
        except BaseException as exc:  # noqa: BLE001 - 記錄後重新拋出
            error = exc
            raise
        finally:
            duration_ms = int((time.monotonic() - step.started_monotonic) * 1000)
            metrics = step.metrics
            record = {
                "schema_version": SCHEMA_VERSION,
                "run_id": self.run_id,
                "step": step.name,
                "stage": step.stage,
                "status": "failed" if error else "succeeded",
                "started_at": step.started_at,
                "ended_at": _now(),
                "duration_ms": duration_ms,
                "api_wait_ms": metrics.api_wait_ms,
                "rate_limit_wait_ms": metrics.rate_limit_wait_ms,
                "retry_wait_ms": metrics.retry_wait_ms,
                "compute_ms": max(
                    0,
                    duration_ms
                    - metrics.api_wait_ms
                    - metrics.rate_limit_wait_ms
                    - metrics.retry_wait_ms,
                ),
                "api_calls": metrics.api_calls,
                "api_errors": metrics.api_errors,
                "cache_hits": metrics.cache_hits,
                "rate_limit_hits": metrics.rate_limit_hits,
                "metadata": step.metadata,
                "error_type": type(error).__name__ if error else None,
                "error_message": str(error) if error else None,
            }
            with self.steps_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            self._current = None
            self._write_run(status="running", current_step=None)

    def record_step(
        self,
        name: str,
        stage: str,
        duration_ms: int,
        *,
        status: str = "succeeded",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """記錄一個已完成的子步驟（例如回歸與共變異數的內部計時）。"""
        now = _now()
        record = {
            "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id,
            "step": name,
            "stage": stage,
            "status": status,
            "started_at": now,
            "ended_at": now,
            "duration_ms": max(0, int(duration_ms)),
            "api_wait_ms": 0,
            "rate_limit_wait_ms": 0,
            "retry_wait_ms": 0,
            "compute_ms": max(0, int(duration_ms)),
            "api_calls": 0,
            "api_errors": 0,
            "cache_hits": 0,
            "rate_limit_hits": 0,
            "metadata": metadata or {},
            "error_type": None,
            "error_message": None,
        }
        with self.steps_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def record_api(
        self,
        *,
        duration_ms: int,
        status: int,
        cache_hit: bool = False,
        rate_limited: bool = False,
    ) -> None:
        if self._current is None:
            return
        metrics = self._current.metrics
        if cache_hit:
            metrics.cache_hits += 1
            return
        metrics.api_calls += 1
        metrics.api_wait_ms += max(0, duration_ms)
        if status >= 400:
            metrics.api_errors += 1
        if rate_limited:
            metrics.rate_limit_hits += 1

    def record_wait(self, kind: str, duration_ms: int) -> None:
        if self._current is None or duration_ms <= 0:
            return
        metrics = self._current.metrics
        if kind == "rate_limit":
            metrics.rate_limit_wait_ms += duration_ms
        elif kind == "retry":
            metrics.retry_wait_ms += duration_ms

    def finish(
        self,
        *,
        status: str = "succeeded",
        error: BaseException | None = None,
        artifacts: list[str] | None = None,
        counts: dict[str, Any] | None = None,
    ) -> None:
        if self._finished:
            return
        self._finished = True
        ended_at = _now()
        duration_ms = int((time.monotonic() - self.started_monotonic) * 1000)
        steps = [
            json.loads(line)
            for line in self.steps_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        api_wait_ms = sum(int(step.get("api_wait_ms", 0)) for step in steps)
        rate_limit_wait_ms = sum(
            int(step.get("rate_limit_wait_ms", 0)) for step in steps
        )
        retry_wait_ms = sum(int(step.get("retry_wait_ms", 0)) for step in steps)
        payload = self._run_payload(status=status, current_step=None)
        payload.update(
            {
                "ended_at": ended_at,
                "duration_ms": duration_ms,
                "api_wait_ms": api_wait_ms,
                "rate_limit_wait_ms": rate_limit_wait_ms,
                "retry_wait_ms": retry_wait_ms,
                "compute_ms": max(
                    0, duration_ms - api_wait_ms - rate_limit_wait_ms - retry_wait_ms
                ),
                "api_calls": sum(int(step.get("api_calls", 0)) for step in steps),
                "cache_hits": sum(int(step.get("cache_hits", 0)) for step in steps),
                "api_errors": sum(int(step.get("api_errors", 0)) for step in steps),
                "rate_limit_hits": sum(
                    int(step.get("rate_limit_hits", 0)) for step in steps
                ),
                "counts": counts or {},
                "artifacts": artifacts or [],
                "error_type": type(error).__name__ if error else None,
                "error_message": str(error) if error else None,
            }
        )
        (self.run_dir / "run.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        EXECUTIONS.mkdir(parents=True, exist_ok=True)
        with INDEX_PATH.open("a", encoding="utf-8") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
            fcntl.flock(handle, fcntl.LOCK_UN)
        self._write_current(status=status, current_step=None)


_active: RunLogger | None = None


@contextmanager
def run(
    pipeline: str,
    *,
    trigger: str = "manual",
    parent_run_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[RunLogger]:
    """建立 run；例外會記錄 failed。"""
    global _active
    logger = RunLogger(
        pipeline,
        trigger=trigger,
        parent_run_id=parent_run_id,
        metadata=metadata,
    )
    previous = _active
    _active = logger
    try:
        yield logger
    except BaseException as exc:  # noqa: BLE001 - 記錄後重新拋出
        logger.finish(status="failed", error=exc)
        raise
    else:
        logger.finish(status="succeeded")
    finally:
        _active = previous


def record_api(
    *,
    duration_ms: int,
    status: int,
    cache_hit: bool = False,
    rate_limited: bool = False,
) -> None:
    if _active is not None:
        _active.record_api(
            duration_ms=duration_ms,
            status=status,
            cache_hit=cache_hit,
            rate_limited=rate_limited,
        )


def record_wait(kind: str, duration_ms: int) -> None:
    if _active is not None:
        _active.record_wait(kind, duration_ms)


def load_index(limit: int = 20) -> list[dict[str, Any]]:
    """讀取最近 run 摘要；壞行略過。"""
    if not INDEX_PATH.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in INDEX_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows[-limit:][::-1]


def load_steps(run_id: str) -> list[dict[str, Any]]:
    """讀取指定 run 的 steps。"""
    path = EXECUTIONS / run_id / "steps.jsonl"
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def current_run() -> dict[str, Any] | None:
    """讀取 current.json；若 pid 已不存在則視為 stale。"""
    if not CURRENT_PATH.is_file():
        return None
    try:
        payload = json.loads(CURRENT_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if payload.get("status") != "running":
        return None
    pid = payload.get("pid")
    if isinstance(pid, int):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return None
        except PermissionError:
            pass
    return payload
