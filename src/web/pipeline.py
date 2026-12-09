"""Pipeline 唯讀 API：執行紀錄、覆蓋率、耗時與 ETA。"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow.parquet as pq
from fastapi import APIRouter

from src.config import PROJECT_ROOT
from src.data.snapshot import latest_manifest
from src.obs.runlog import (
    current_run,
    load_index,
    load_steps,
)

router = APIRouter()
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_SECONDS = 8.0


def _rows(path: Path) -> int:
    if not path.is_file():
        return 0
    try:
        return int(pq.ParquetFile(path).metadata.num_rows)
    except (OSError, ValueError):
        return 0


def _stocks(path: Path) -> int:
    if not path.is_file():
        return 0
    try:
        frame = pd.read_parquet(path, columns=["stock_id"])
    except (OSError, ValueError, KeyError):
        return 0
    return int(frame["stock_id"].astype(str).nunique())


def _coverage() -> dict[str, Any]:
    clean = PROJECT_ROOT / "data" / "clean_full"
    candidates = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    total = 0
    if candidates.is_file():
        total = int(pd.read_csv(candidates, usecols=["stock_id"]).shape[0])
    datasets = {}
    for name in (
        "daily_prices",
        "monthly_revenue",
        "institutional_flows",
        "daily_valuation",
        "security_master",
    ):
        path = clean / f"{name}.parquet"
        datasets[name] = {
            "stocks": _stocks(path),
            "rows": _rows(path),
        }
    shares = PROJECT_ROOT / "data" / "clean" / "shareholding.parquet"
    actions = PROJECT_ROOT / "data" / "clean" / "corporate_actions.parquet"
    coverage_path = (
        PROJECT_ROOT / "data" / "clean" / "corporate_actions_coverage.json"
    )
    checked_actions = 0
    if coverage_path.is_file():
        try:
            payload = json.loads(coverage_path.read_text(encoding="utf-8"))
            checked_actions = len(payload.get("stocks", {}))
        except (OSError, json.JSONDecodeError):
            checked_actions = 0
    shares_coverage_path = (
        PROJECT_ROOT / "data" / "clean" / "shareholding_coverage.json"
    )
    checked_shares = 0
    if shares_coverage_path.is_file():
        try:
            payload = json.loads(shares_coverage_path.read_text(encoding="utf-8"))
            checked_shares = len(payload.get("stocks", {}))
        except (OSError, json.JSONDecodeError):
            checked_shares = 0
    stocks = int(datasets["security_master"]["stocks"])
    return {
        "universe_total": total,
        "clean_full_stocks": stocks,
        "datasets": datasets,
        "shares": {
            "stocks": _stocks(shares),
            "missing": max(0, stocks - _stocks(shares)),
            "rows": _rows(shares),
            "checked": checked_shares,
        },
        "actions": {
            "stocks": _stocks(actions),
            "rows": _rows(actions),
            "checked_stocks": checked_actions,
            "missing": max(0, stocks - checked_actions),
        },
        "remaining": max(0, total - stocks),
    }


def _stage_status(
    pipeline: str,
    stage: str,
    *,
    latest_by_pipeline: dict[str, dict[str, Any]],
    current: dict[str, Any] | None,
) -> dict[str, Any]:
    if current and current.get("status") == "running":
        current_step = str(current.get("current_step") or "")
        if stage in current_step:
            return {
                "status": "running",
                "run_id": current.get("run_id"),
                "started_at": current.get("started_at"),
                "duration_ms": None,
                "api_wait_ms": None,
                "rate_limit_wait_ms": None,
            }
    item = latest_by_pipeline.get(pipeline)
    if not item:
        return {
            "status": "idle",
            "run_id": None,
            "started_at": None,
            "duration_ms": None,
            "api_wait_ms": None,
            "rate_limit_wait_ms": None,
        }
    return {
        "status": item.get("status", "unknown"),
        "run_id": item.get("run_id"),
        "started_at": item.get("started_at"),
        "duration_ms": item.get("duration_ms"),
        "api_wait_ms": item.get("api_wait_ms"),
        "rate_limit_wait_ms": item.get("rate_limit_wait_ms"),
    }


def _eta(runs: list[dict[str, Any]], remaining: int) -> dict[str, Any]:
    fetch_runs = [
        run
        for run in runs
        if run.get("pipeline") in {"fetch_full", "full_ingest"}
        and run.get("status") == "succeeded"
    ][:6]
    added = [
        float((run.get("counts") or {}).get("stocks_added", 0))
        for run in fetch_runs
        if float((run.get("counts") or {}).get("stocks_added", 0)) > 0
    ]
    # 免費層每小時一批；用新增檔數中位數估算，不用 cache-only 的極短耗時。
    rate = float(pd.Series(added).median()) if added else 55.0
    hours = remaining / rate if rate > 0 else None
    eta_at = (
        (datetime.now().astimezone() + timedelta(hours=hours)).isoformat(
            timespec="minutes"
        )
        if hours is not None and hours < 24 * 30
        else None
    )
    return {
        "stocks_per_hour": round(rate, 1),
        "remaining": remaining,
        "eta_hours": round(hours, 2) if hours is not None else None,
        "eta_at": eta_at,
        "basis": "每次抓取新增檔數中位數 / 1 小時；沒有新增紀錄時用預設 55 檔／小時",
    }


def _bottlenecks(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for run in runs[:10]:
        run_id = str(run.get("run_id", ""))
        for step in load_steps(run_id):
            rows.append(
                {
                    "step": step.get("step"),
                    "stage": step.get("stage"),
                    "run_id": run_id,
                    "duration_ms": step.get("duration_ms", 0),
                    "api_wait_ms": step.get("api_wait_ms", 0),
                    "rate_limit_wait_ms": step.get("rate_limit_wait_ms", 0),
                }
            )
    frame = pd.DataFrame(rows)
    if frame.empty:
        return []
    grouped = (
        frame.groupby(["step", "stage"], dropna=False)
        .agg(
            duration_ms=("duration_ms", "sum"),
            api_wait_ms=("api_wait_ms", "sum"),
            rate_limit_wait_ms=("rate_limit_wait_ms", "sum"),
            runs=("run_id", "nunique"),
        )
        .reset_index()
        .sort_values("duration_ms", ascending=False)
        .head(5)
    )
    return grouped.to_dict("records")


def payload() -> dict[str, Any]:
    """組裝 Pipeline 頁資料；8 秒快取。"""
    cached = _CACHE.get("payload")
    now = time.monotonic()
    if cached and now - cached[0] < _CACHE_SECONDS:
        return cached[1]
    index = load_index(30)
    latest_by_pipeline: dict[str, dict[str, Any]] = {}
    for item in index:
        pipeline = str(item.get("pipeline", ""))
        latest_by_pipeline.setdefault(pipeline, item)
    coverage = _coverage()
    current = current_run()
    snapshot = latest_manifest()
    stages = [
        {
            "id": "universe",
            "label": "宇宙清單",
            "status": "ok",
            "detail": f"{coverage['universe_total']:,} 檔候選",
        },
        {
            "id": "fetch",
            "label": "抓取原始資料",
            "detail": f"{coverage['clean_full_stocks']:,} / {coverage['universe_total']:,}",
            **_stage_status(
                "fetch_full",
                "fetch",
                latest_by_pipeline=latest_by_pipeline,
                current=current,
            ),
        },
        {
            "id": "clean",
            "label": "清理／合併",
            "detail": f"{coverage['datasets']['daily_prices']['rows']:,} 筆日行情",
            **_stage_status(
                "rebuild",
                "clean",
                latest_by_pipeline=latest_by_pipeline,
                current=current,
            ),
        },
        {
            "id": "adjust",
            "label": "還原價／公司行動",
            "detail": f"{coverage['actions']['rows']:,} 筆事件",
            **_stage_status(
                "rebuild",
                "adjust",
                latest_by_pipeline=latest_by_pipeline,
                current=current,
            ),
        },
        {
            "id": "gap",
            "label": "跳空分類",
            "detail": "true-gap classifier",
            **_stage_status(
                "gap_classifier",
                "validate",
                latest_by_pipeline=latest_by_pipeline,
                current=current,
            ),
        },
        {
            "id": "exposures",
            "label": "因子曝露",
            "detail": "monthly exposures",
            **_stage_status(
                "risk",
                "exposure",
                latest_by_pipeline=latest_by_pipeline,
                current=current,
            ),
        },
        {
            "id": "regression",
            "label": "橫斷面回歸",
            "detail": "WLS / cap-weighted market",
            **_stage_status(
                "risk",
                "regression",
                latest_by_pipeline=latest_by_pipeline,
                current=current,
            ),
        },
        {
            "id": "risk",
            "label": "風險模型",
            "detail": "EWMA covariance + specific",
            **_stage_status(
                "risk",
                "risk",
                latest_by_pipeline=latest_by_pipeline,
                current=current,
            ),
        },
        {
            "id": "validate",
            "label": "驗收",
            "detail": "walk-forward bias",
            **_stage_status(
                "risk",
                "validation",
                latest_by_pipeline=latest_by_pipeline,
                current=current,
            ),
        },
        {
            "id": "snapshot",
            "label": "資料快照",
            "status": (
                "succeeded"
                if snapshot and snapshot.get("status") == "complete"
                else "incomplete"
                if snapshot
                else "idle"
            ),
            "detail": (
                f"{snapshot.get('status')} · {snapshot.get('snapshot_id')}"
                if snapshot
                else "manual freeze"
            ),
            "run_id": snapshot.get("snapshot_id") if snapshot else None,
            "started_at": snapshot.get("created_at") if snapshot else None,
            "duration_ms": None,
            "api_wait_ms": None,
            "rate_limit_wait_ms": None,
        },
    ]
    result = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "snapshot": snapshot,
        "coverage": coverage,
        "current_run": current,
        "stages": stages,
        "recent_runs": index[:10],
        "bottlenecks": _bottlenecks(index),
        "eta": _eta(index, coverage["remaining"]),
    }
    _CACHE["payload"] = (now, result)
    return result


@router.get("/api/pipeline")
def pipeline_summary() -> dict[str, Any]:
    return payload()
