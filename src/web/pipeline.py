"""Pipeline 唯讀 API：流程節點、結果品質、覆蓋率與執行紀錄。

燈號代表「結果能不能用」，不是程式有沒有跑完：
- ok：結果可用
- warn：需注意（未完成、未解釋、snapshot 不完整、資料過期）
- processing：處理中
- failed：執行失敗或驗收未通過
- unprocessed：尚未處理
"""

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
from src.obs.runlog import current_run, load_index, load_steps

router = APIRouter()
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_SECONDS = 8.0

NODE_HOURS = {
    "price": 2.0,
    "shares": 6.0,
    "actions": 6.0,
    "clean": 3.0,
    "gap": 24.0,
    "snapshot": 24.0,
    "model": 24.0,
}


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


def _json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _coverage() -> dict[str, Any]:
    clean = PROJECT_ROOT / "data" / "clean_full"
    candidates = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    total = 0
    if candidates.is_file():
        total = int(pd.read_csv(candidates, usecols=["stock_id"]).shape[0])
    datasets: dict[str, Any] = {}
    for name in (
        "daily_prices",
        "monthly_revenue",
        "institutional_flows",
        "daily_valuation",
        "security_master",
    ):
        path = clean / f"{name}.parquet"
        stocks = _stocks(path)
        datasets[name] = {
            "stocks": stocks,
            "rows": _rows(path),
            "missing": max(0, total - stocks),
        }
    shares = PROJECT_ROOT / "data" / "clean" / "shareholding.parquet"
    actions = PROJECT_ROOT / "data" / "clean" / "corporate_actions.parquet"
    action_coverage = _json(
        PROJECT_ROOT / "data" / "clean" / "corporate_actions_coverage.json"
    ).get("stocks", {})
    checked = (
        len(action_coverage)
        if isinstance(action_coverage, dict)
        else 0
    )
    shares_coverage = _json(
        PROJECT_ROOT / "data" / "clean" / "shareholding_coverage.json"
    ).get("stocks", {})
    checked_shares = len(shares_coverage) if isinstance(shares_coverage, dict) else 0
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
            "stocks": checked,
            "checked_stocks": checked,
            "event_stocks": _stocks(actions),
            "events": _rows(actions),
            "missing": max(0, stocks - checked),
        },
        "remaining": max(0, total - stocks),
    }


def _run_for(index: list[dict[str, Any]], pipeline: str) -> dict[str, Any] | None:
    return next((run for run in index if run.get("pipeline") == pipeline), None)


def _snapshot_run(index: list[dict[str, Any]], snapshot_id: str | None) -> dict[str, Any] | None:
    if not snapshot_id:
        return None
    for run in index:
        if run.get("pipeline") != "risk":
            continue
        metadata = run.get("metadata") or {}
        if metadata.get("snapshot") == snapshot_id:
            return run
    return None


def _steps(run_id: str | None) -> list[dict[str, Any]]:
    return load_steps(run_id) if run_id else []


def _step(run_id: str | None, name: str) -> dict[str, Any] | None:
    matches = [step for step in _steps(run_id) if step.get("step") == name]
    return matches[-1] if matches else None


def _snapshot_report(snapshot_id: str | None) -> dict[str, Any] | None:
    if not snapshot_id:
        return None
    reports = PROJECT_ROOT / "reports"
    for path in sorted(reports.glob("*/summary.json"), reverse=True):
        payload = _json(path)
        if payload.get("snapshot_id") == snapshot_id:
            return payload
    return None


def _age_hours(value: str | None) -> float | None:
    if not value:
        return None
    try:
        dt = pd.Timestamp(value)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.tz_localize("Asia/Taipei")
    delta = datetime.now().astimezone() - dt.to_pydatetime()
    return max(0.0, delta.total_seconds() / 3600.0)


def _stale(value: str | None, hours: float) -> bool:
    age = _age_hours(value)
    return age is not None and age > hours


def _fmt_age(age: float | None) -> str:
    if age is None:
        return "未知"
    if age < 1:
        return f"{age * 60:.0f} 分鐘前"
    if age < 24:
        return f"{age:.1f} 小時前"
    return f"{age / 24:.1f} 天前"


def _counts(
    done: int = 0,
    processing: int = 0,
    unprocessed: int = 0,
    failed: int = 0,
) -> dict[str, int]:
    return {
        "done": int(done),
        "processing": int(processing),
        "unprocessed": int(unprocessed),
        "failed": int(failed),
    }


def _node(
    *,
    node_id: str,
    name: str,
    unit: str,
    scope: str,
    status: str,
    status_label: str,
    reason: str,
    counts: dict[str, int],
    purpose: str,
    how: str,
    details: list[str],
    execution_status: str = "未執行",
    result_quality: str = "未知",
    last_run: dict[str, Any] | None = None,
    age_hours: float | None = None,
    snapshot_id: str | None = None,
) -> dict[str, Any]:
    return {
        "id": node_id,
        "name": name,
        "unit": unit,
        "scope": scope,
        "status": status,
        "status_label": status_label,
        "reason": reason,
        "counts": counts,
        "purpose": purpose,
        "how": how,
        "details": details,
        "execution_status": execution_status,
        "result_quality": result_quality,
        "last_run": last_run,
        "age_hours": age_hours,
        "age_label": _fmt_age(age_hours),
        "snapshot_id": snapshot_id,
    }


def _execution(run: dict[str, Any] | None, current: dict[str, Any] | None, pipeline: str) -> str:
    if current and current.get("pipeline") == pipeline:
        return "處理中"
    if not run:
        return "未執行"
    if (run.get("metadata") or {}).get("backfill"):
        return "成功（coverage backfill）"
    return "成功" if run.get("status") == "succeeded" else "失敗"


def _result_from_run(run: dict[str, Any] | None) -> str:
    if not run:
        return "未知"
    if run.get("status") == "failed":
        return "不可用"
    return "需注意" if run.get("status") == "rate_limited" else "可用"


def _snapshot_ready(snapshot: dict[str, Any] | None) -> bool:
    return bool(
        snapshot
        and snapshot.get("status") == "complete"
        and snapshot.get("model_ready") is True
    )


def _model_status(snapshot: dict[str, Any] | None, report: dict[str, Any] | None) -> str:
    if not report:
        return "unprocessed"
    if not _snapshot_ready(snapshot):
        return "warn"
    bias = (report.get("validation") or {}).get("factor") or {}
    if bias:
        lower = float(bias.get("lower", 0))
        upper = float(bias.get("upper", 0))
        value = float(bias.get("bias", 0))
        if value < lower or value > upper:
            return "failed"
    return "ok"


def _model_result(snapshot: dict[str, Any] | None, report: dict[str, Any] | None) -> str:
    if not report:
        return "未知"
    if not _snapshot_ready(snapshot):
        return "需注意（snapshot 非 model-ready）"
    bias = (report.get("validation") or {}).get("factor") or {}
    lower = float(bias.get("lower", 0))
    upper = float(bias.get("upper", 0))
    value = float(bias.get("bias", 0))
    return "可用" if lower <= value <= upper else "不可用"


def _eta(runs: list[dict[str, Any]], remaining: int) -> dict[str, Any]:
    fetch_runs = [
        run
        for run in runs
        if run.get("pipeline") in {"fetch_full", "full_ingest"}
        and run.get("status") == "succeeded"
    ][:8]
    added = [
        float((run.get("counts") or {}).get("stocks_added", 0))
        for run in fetch_runs
        if float((run.get("counts") or {}).get("stocks_added", 0)) > 0
    ]
    if not added:
        return {
            "measured": False,
            "stocks_per_hour": None,
            "remaining": remaining,
            "eta_hours": None,
            "eta_at": None,
            "basis": "尚無新增檔數實測，無法估計",
        }
    rate = float(pd.Series(added).median())
    hours = remaining / rate if rate > 0 else None
    eta_at = (
        (datetime.now().astimezone() + timedelta(hours=hours)).isoformat(timespec="minutes")
        if hours is not None and hours < 24 * 30
        else None
    )
    return {
        "measured": True,
        "stocks_per_hour": round(rate, 1),
        "remaining": remaining,
        "eta_hours": round(hours, 2) if hours is not None else None,
        "eta_at": eta_at,
        "basis": "最近成功批次的新增檔數中位數 ÷ 1 小時",
    }


def _bottlenecks(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for run in runs[:10]:
        run_id = str(run.get("run_id", ""))
        for step in _steps(run_id):
            if step.get("step") in {"cross_sectional_regression", "factor_covariance"}:
                continue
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
    """組裝 Pipeline 節點與下方明細；8 秒快取。"""
    cached = _CACHE.get("payload")
    now = time.monotonic()
    if cached and now - cached[0] < _CACHE_SECONDS:
        return cached[1]

    index = load_index(40)
    current = current_run()
    coverage = _coverage()
    snapshot = latest_manifest()
    snapshot_id = snapshot.get("snapshot_id") if snapshot else None
    report = _snapshot_report(snapshot_id)
    risk_run = _snapshot_run(index, snapshot_id) or _run_for(index, "risk")
    price_run = _run_for(index, "fetch_full")
    shares_run = _run_for(index, "governance_shares")
    actions_run = _run_for(index, "governance_actions")
    clean_run = _run_for(index, "rebuild")
    gap_run = _run_for(index, "gap_classifier")
    gap_summary = _json(PROJECT_ROOT / "reports" / "data_quality" / "gap_summary.json")
    progress = _json(PROJECT_ROOT / "data" / "raw" / "finmind" / "full_progress.json")
    clean_stocks = coverage["clean_full_stocks"]
    total = coverage["universe_total"]
    gap_events = int(gap_summary.get("events", 0))
    gap_unresolved = int(gap_summary.get("unexplained", 0))
    zero_price_rows = int(gap_summary.get("zero_price_rows", 0))
    shares_done = int(coverage["shares"]["stocks"])
    shares_checked = int(coverage["shares"]["checked"])
    actions_done = int(coverage["actions"]["checked_stocks"])

    def model_node(
        node_id: str,
        name: str,
        step_name: str,
        details: list[str],
        *,
        status: str | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        step = _step(risk_run.get("run_id") if risk_run else None, step_name)
        model_status = status or _model_status(snapshot, report)
        model_reason = reason or (
            "尚未用目前 snapshot 跑模型"
            if not report
            else "snapshot 非 model-ready，結果僅供診斷"
            if not _snapshot_ready(snapshot)
            else "模型結果可用"
        )
        return _node(
            node_id=node_id,
            name=name,
            unit="執行",
            scope="snapshot",
            status=model_status,
            status_label={
                "ok": "正常",
                "warn": "需注意",
                "failed": "未通過",
                "unprocessed": "未處理",
                "processing": "處理中",
            }.get(model_status, model_status),
            reason=model_reason,
            counts=_counts(done=1 if report else 0, unprocessed=0 if report else 1),
            purpose=(
                "把 snapshot 轉成可比較的因子曝露，供回歸與風險模型使用。"
                if node_id == "exposures"
                else "估計因子報酬與風險結構。"
                if node_id == "regression"
                else "產生 covariance、specific risk 與風險貢獻。"
                if node_id == "risk"
                else "用樣本外 bias 判斷模型結果能不能用。"
            ),
            how=(
                "月底曝露落後一期；Beta、動能、殘差波動、流動性、Value、Size、產業。"
                if node_id == "exposures"
                else "cap-weighted market + sqrt(市值) WLS 的 style／產業回歸。"
                if node_id == "regression"
                else "EWMA factor covariance + specific variance；Ledoit-Wolf 作基準。"
                if node_id == "risk"
                else "walk-forward bias、分期 bias、隨機組合與 Ledoit-Wolf 對照。"
            ),
            details=details,
            execution_status=_execution(risk_run, current, "risk"),
            result_quality=_model_result(snapshot, report),
            last_run=(
                {
                    "run_id": risk_run.get("run_id"),
                    "status": risk_run.get("status"),
                    "started_at": risk_run.get("started_at"),
                    "duration_ms": step.get("duration_ms") if step else None,
                    "api_calls": step.get("api_calls") if step else None,
                    "api_wait_ms": step.get("api_wait_ms") if step else None,
                    "cache_hits": step.get("cache_hits") if step else None,
                }
                if risk_run
                else None
            ),
            age_hours=_age_hours(risk_run.get("started_at") if risk_run else None),
            snapshot_id=snapshot_id,
        )

    validation_report = (report or {}).get("validation") or {}
    factor = validation_report.get("factor") or {}
    if factor:
        bias = float(factor.get("bias", 0))
        lower = float(factor.get("lower", 0))
        upper = float(factor.get("upper", 0))
        validation_status = "ok" if lower <= bias <= upper else "failed"
        validation_label = "正常" if validation_status == "ok" else "未通過"
        validation_reason = (
            f"bias {bias:.3f} 在 {lower:.3f}–{upper:.3f} 內"
            if validation_status == "ok"
            else f"bias {bias:.3f} 超出 {lower:.3f}–{upper:.3f}"
        )
    else:
        validation_status = "unprocessed"
        validation_label = "未處理"
        validation_reason = "尚未有 snapshot 對應的風險報告"

    snapshot_quality = "可用" if _snapshot_ready(snapshot) else "需注意" if snapshot else "未知"
    validation_quality = (
        "不可用"
        if validation_status == "failed"
        else "可用"
        if validation_status == "ok"
        else "未知"
    )
    nodes = [
        _node(
            node_id="universe",
            name="股票清單",
            unit="股票",
            scope="live",
            status="ok" if total > 0 else "unprocessed",
            status_label="正常" if total > 0 else "未處理",
            reason=f"候選 {total:,} 檔；含歷史下市股",
            counts=_counts(done=total),
            purpose="定義可交易宇宙，避免用今日清單或今日市值挑股。",
            how="讀取 config/full_universe_candidates.csv；不因目前上市狀態篩選。",
            details=[f"候選 {total:,} 檔", "歷史下市股留在清單，降低生存者偏誤"],
            result_quality="可用" if total > 0 else "未知",
            snapshot_id=snapshot_id,
        ),
        _node(
            node_id="price",
            name="價量與營收",
            unit="股票",
            scope="live",
            status=(
                "processing"
                if current and current.get("pipeline") == "fetch_full"
                else "failed"
                if price_run and price_run.get("status") == "failed"
                else "warn"
                if total - clean_stocks > 0
                or _stale(price_run.get("started_at") if price_run else None, NODE_HOURS["price"])
                else "ok"
            ),
            status_label=(
                "處理中"
                if current and current.get("pipeline") == "fetch_full"
                else "執行失敗"
                if price_run and price_run.get("status") == "failed"
                else "需注意"
                if total - clean_stocks > 0
                or _stale(price_run.get("started_at") if price_run else None, NODE_HOURS["price"])
                else "正常"
            ),
            reason=(
                f"{clean_stocks:,} / {total:,} 檔已進 clean_full；"
                f"未處理 {max(0, total - clean_stocks):,} 檔"
            ),
            counts=_counts(
                done=clean_stocks,
                processing=1
                if current and current.get("pipeline") == "fetch_full"
                else 0,
                unprocessed=max(0, total - clean_stocks),
                failed=len(progress.get("failed", {}) or {}),
            ),
            purpose="抓取日行情、月營收、法人、估值與基準指數，並保留快取。",
            how="FinMind 逐檔抓取；快取優先，遇 402/429 記錄限流，不阻塞前端。",
            details=[
                f"日行情 {coverage['datasets']['daily_prices']['stocks']:,} 檔／"
                f"{coverage['datasets']['daily_prices']['rows']:,} 筆",
                f"月營收 {coverage['datasets']['monthly_revenue']['stocks']:,} 檔／"
                f"{coverage['datasets']['monthly_revenue']['rows']:,} 筆",
                f"法人 {coverage['datasets']['institutional_flows']['stocks']:,} 檔",
                f"估值 {coverage['datasets']['daily_valuation']['stocks']:,} 檔",
                f"本批失敗 {len(progress.get('failed', {}) or {})} 檔"
                if progress.get("failed")
                else "本批失敗 0 檔",
            ],
            execution_status=_execution(price_run, current, "fetch_full"),
            result_quality="需注意" if total - clean_stocks > 0 else "可用",
            last_run=price_run,
            age_hours=_age_hours(price_run.get("started_at") if price_run else None),
            snapshot_id=snapshot_id,
        ),
        _node(
            node_id="shares",
            name="發行股數",
            unit="股票",
            scope="live",
            status=(
                "processing"
                if current and current.get("pipeline") == "governance_shares"
                else "warn"
                if shares_checked < clean_stocks or shares_done < clean_stocks
                else "ok"
            ),
            status_label=(
                "處理中"
                if current and current.get("pipeline") == "governance_shares"
                else "需注意"
                if shares_checked < clean_stocks or shares_done < clean_stocks
                else "正常"
            ),
            reason=(
                f"{shares_checked:,} / {clean_stocks:,} 已查；"
                f"{shares_done:,} 有股數、{max(0, clean_stocks - shares_done):,} 查無資料"
            ),
            counts=_counts(
                done=shares_checked,
                processing=1
                if current and current.get("pipeline") == "governance_shares"
                else 0,
                unprocessed=max(0, clean_stocks - shares_checked),
            ),
            purpose="提供總發行股數，計算總市值與 Size 因子。",
            how="FinMind TaiwanStockShareholding；只算總市值，free float 仍缺。",
            details=[
                f"股數 {coverage['shares']['rows']:,} 筆",
                f"已查 {shares_checked:,} / {clean_stocks:,} 檔",
                f"有資料 {shares_done:,} 檔；查無資料 {max(0, clean_stocks - shares_done):,} 檔",
                "free float 未取得；Size 只代表總市值",
            ],
            execution_status=_execution(shares_run, current, "governance_shares"),
            result_quality="需注意" if shares_done < clean_stocks else "可用",
            last_run=shares_run,
            age_hours=_age_hours(shares_run.get("started_at") if shares_run else None),
            snapshot_id=snapshot_id,
        ),
        _node(
            node_id="actions",
            name="公司行動",
            unit="股票",
            scope="live",
            status=(
                "processing"
                if current and current.get("pipeline") == "governance_actions"
                else "warn"
                if clean_stocks - actions_done > 0
                or not actions_run
                else "ok"
            ),
            status_label=(
                "處理中"
                if current and current.get("pipeline") == "governance_actions"
                else "需注意"
                if clean_stocks - actions_done > 0 or not actions_run
                else "正常"
            ),
            reason=(
                f"已查 {actions_done:,} / {clean_stocks:,} 檔；"
                f"未查 {max(0, clean_stocks - actions_done):,} 檔；"
                f"事件 {coverage['actions']['events']:,} 筆／"
                f"{coverage['actions']['event_stocks']:,} 檔"
            ),
            counts=_counts(
                done=actions_done,
                processing=1
                if current and current.get("pipeline") == "governance_actions"
                else 0,
                unprocessed=max(0, clean_stocks - actions_done),
            ),
            purpose="取得減資、分割、面額變更的官方 before/after 參考價，修正還原價。",
            how="FinMind 逐檔減資＋全市場分割／面額變更；沒有事件的股票也算已查。",
            details=[
                f"已查 {actions_done:,} 檔（含 0 事件）",
                f"有事件 {coverage['actions']['event_stocks']:,} 檔／"
                f"{coverage['actions']['events']:,} 筆",
                f"未查 {max(0, clean_stocks - actions_done):,} 檔",
            ],
            execution_status=_execution(actions_run, current, "governance_actions"),
            result_quality="需注意" if clean_stocks - actions_done > 0 else "可用",
            last_run=actions_run,
            age_hours=_age_hours(actions_run.get("started_at") if actions_run else None),
            snapshot_id=snapshot_id,
        ),
        _node(
            node_id="clean",
            name="清理與還原",
            unit="股票",
            scope="snapshot",
            status=(
                "processing"
                if current and current.get("pipeline") == "rebuild"
                else "failed"
                if clean_run and clean_run.get("status") == "failed"
                else "warn"
                if not snapshot or snapshot.get("coverage", {}).get("clean_full_stocks") != clean_stocks
                else "ok"
            ),
            status_label=(
                "處理中"
                if current and current.get("pipeline") == "rebuild"
                else "執行失敗"
                if clean_run and clean_run.get("status") == "failed"
                else "需注意"
                if not snapshot or snapshot.get("coverage", {}).get("clean_full_stocks") != clean_stocks
                else "正常"
            ),
            reason=(
                "snapshot 尚未建立"
                if not snapshot
                else f"snapshot 股票數 {snapshot.get('coverage', {}).get('clean_full_stocks', 0):,}"
                f"；live {clean_stocks:,}"
            ),
            counts=_counts(
                done=int(snapshot.get("coverage", {}).get("clean_full_stocks", 0)) if snapshot else 0,
                processing=1 if current and current.get("pipeline") == "rebuild" else 0,
                unprocessed=0 if snapshot else 1,
            ),
            purpose="把原始 JSON 轉成 schema 固定的 clean tables，套用股利與公司行動還原。",
            how="價格零值轉缺值、股利與公司行動 before/after、schema 與主鍵檢查。",
            details=[
                f"日行情 {coverage['datasets']['daily_prices']['rows']:,} 筆",
                f"公司行動 {coverage['actions']['events']:,} 筆",
                f"quality abnormal {int((snapshot or {}).get('quality', {}).get('abnormal_count', 0)):,} 筆"
                if snapshot
                else "quality 未知",
            ],
            execution_status=_execution(clean_run, current, "rebuild"),
            result_quality="需注意" if not snapshot else "可用",
            last_run=clean_run,
            age_hours=_age_hours(clean_run.get("started_at") if clean_run else None),
            snapshot_id=snapshot_id,
        ),
        _node(
            node_id="gap",
            name="跳空分類",
            unit="事件",
            scope="snapshot",
            status=(
                "processing"
                if current and current.get("pipeline") == "gap_classifier"
                else "failed"
                if gap_run and gap_run.get("status") == "failed"
                else "warn"
                if gap_unresolved > 0 or zero_price_rows > 0
                else "ok"
            ),
            status_label=(
                "處理中"
                if current and current.get("pipeline") == "gap_classifier"
                else "執行失敗"
                if gap_run and gap_run.get("status") == "failed"
                else "需注意"
                if gap_unresolved > 0 or zero_price_rows > 0
                else "正常"
            ),
            reason=(
                f"{gap_events:,} 筆事件；{gap_unresolved:,} 筆未解釋；"
                f"零價格 {zero_price_rows:,} 筆"
                if gap_events
                else "尚未執行"
            ),
            counts=_counts(
                done=max(0, gap_events - gap_unresolved),
                processing=1
                if current and current.get("pipeline") == "gap_classifier"
                else 0,
                unprocessed=gap_unresolved,
            ),
            purpose="逐筆判斷 >漲跌幅門檻的報酬是已知事件、制度例外或未解釋。",
            how="原始價與還原價雙軌；2015-06-01 前 7%、之後 10%；停牌／DR 只當標籤。",
            details=[
                f"事件 {gap_events:,} 筆／{int(gap_summary.get('stocks', 0)):,} 檔",
                f"未解釋 {gap_unresolved:,} 筆",
                f"零價格列 {zero_price_rows:,} 筆／{int(gap_summary.get('zero_price_stocks', 0)):,} 檔",
                *[
                    f"{key}: {value:,}"
                    for key, value in list((gap_summary.get("by_verdict") or {}).items())[:6]
                ],
            ],
            execution_status=_execution(gap_run, current, "gap_classifier"),
            result_quality="需注意" if gap_unresolved > 0 else "可用",
            last_run=gap_run,
            age_hours=_age_hours(gap_run.get("started_at") if gap_run else None),
            snapshot_id=snapshot_id,
        ),
        _node(
            node_id="snapshot",
            name="資料快照",
            unit="執行",
            scope="snapshot",
            status=(
                "processing"
                if current and current.get("pipeline") == "rebuild"
                else "warn"
                if snapshot and not _snapshot_ready(snapshot)
                else "ok"
                if snapshot
                else "unprocessed"
            ),
            status_label=(
                "需注意"
                if snapshot and not _snapshot_ready(snapshot)
                else "正常"
                if snapshot
                else "未處理"
            ),
            reason=(
                f"{snapshot.get('status')} · model_ready={snapshot.get('model_ready', False)}"
                f" · {snapshot.get('snapshot_id')}"
                if snapshot
                else "尚未凍結 snapshot"
            ),
            counts=_counts(done=1 if snapshot else 0, unprocessed=0 if snapshot else 1),
            purpose="固定模型輸入的股票池、clean tables、治理資料、config 與 git 版本。",
            how="內容雜湊命名；manifest 記錄檔案 hash、覆蓋、品質與 frozen 狀態。",
            details=(
                [
                    f"id: {snapshot.get('snapshot_id')}",
                    f"status: {snapshot.get('status')}",
                    f"model_ready: {snapshot.get('model_ready', False)}",
                    f"stocks: {snapshot.get('coverage', {}).get('clean_full_stocks', 0):,}",
                    f"shares: {snapshot.get('coverage', {}).get('shareholding_stocks', 0):,}",
                    f"data_hash: {str(snapshot.get('data_hash', ''))[:8]}",
                    f"created_at: {snapshot.get('created_at')}",
                ]
                if snapshot
                else ["尚未建立；模型不得自稱 baseline"]
            ),
            execution_status="成功" if snapshot else "未執行",
            result_quality=snapshot_quality,
            last_run=None,
            age_hours=_age_hours(snapshot.get("created_at")) if snapshot else None,
            snapshot_id=snapshot_id,
        ),
        model_node(
            "exposures",
            "因子曝露",
            "exposures",
            [
                f"月數 {int((report or {}).get('months', 0)):,}",
                f"平均檔數 {float((report or {}).get('mean_obs', 0)):.1f}",
                "月底曝露落後一期",
            ],
        ),
        model_node(
            "regression",
            "橫斷面回歸",
            "cross_sectional_regression",
            [
                f"平均 R² {float((report or {}).get('mean_r2', 0)):.3f}",
                f"月數 {int((report or {}).get('months', 0)):,}",
                "cap-weighted market + WLS styles/industries",
            ],
        ),
        model_node(
            "risk",
            "風險模型",
            "factor_covariance",
            [
                f"specific vol 中位數 {float((report or {}).get('specific_vol_median', 0)):.4f}",
                "EWMA factor covariance",
                "Ledoit-Wolf 作基準",
            ],
        ),
        _node(
            node_id="validation",
            name="模型驗收",
            unit="執行",
            scope="snapshot",
            status=validation_status,
            status_label=validation_label,
            reason=validation_reason,
            counts=_counts(done=1 if factor else 0, unprocessed=0 if factor else 1),
            purpose="判斷模型結果能不能用；沒通過就不能作正式風險預測或最佳化。",
            how="walk-forward bias；區間依月數；另看分期 bias、隨機組合與 Ledoit-Wolf。",
            details=[
                f"bias {float(factor.get('bias', 0)):.3f}"
                if factor
                else "bias 未知",
                f"區間 {float(factor.get('lower', 0)):.3f}–{float(factor.get('upper', 0)):.3f}"
                if factor
                else "區間未知",
                f"月數 {int(factor.get('months', 0)):,}" if factor else "月數未知",
                f"snapshot {snapshot_id}" if snapshot_id else "snapshot 未知",
            ],
            execution_status=_execution(risk_run, current, "risk"),
            result_quality=validation_quality,
            last_run=(
                {
                    "run_id": risk_run.get("run_id"),
                    "status": risk_run.get("status"),
                    "started_at": risk_run.get("started_at"),
                    "duration_ms": (_step(risk_run.get("run_id"), "walk_forward") or {}).get("duration_ms")
                    if risk_run
                    else None,
                }
                if risk_run
                else None
            ),
            age_hours=_age_hours(risk_run.get("started_at") if risk_run else None),
            snapshot_id=snapshot_id,
        ),
    ]

    stale_hours = {
        "price": NODE_HOURS["price"],
        "shares": NODE_HOURS["shares"],
        "actions": NODE_HOURS["actions"],
        "clean": NODE_HOURS["clean"],
        "gap": NODE_HOURS["gap"],
        "snapshot": NODE_HOURS["snapshot"],
        "exposures": NODE_HOURS["model"],
        "regression": NODE_HOURS["model"],
        "risk": NODE_HOURS["model"],
        "validation": NODE_HOURS["model"],
    }
    for node in nodes:
        threshold = stale_hours.get(node["id"])
        if (
            threshold
            and node["status"] in {"ok", "warn"}
            and node.get("age_hours") is not None
            and node["age_hours"] > threshold
        ):
            node["status"] = "warn"
            node["status_label"] = "需注意"
            node["reason"] = f"{node['reason']}；資料 {node['age_label']} 未更新"

    result = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "snapshot": snapshot,
        "coverage": coverage,
        "current_run": current,
        "nodes": nodes,
        "recent_runs": index[:10],
        "bottlenecks": _bottlenecks(index),
        "eta": _eta(index, coverage["remaining"]),
    }
    _CACHE["payload"] = (now, result)
    return result


@router.get("/api/pipeline")
def pipeline_summary() -> dict[str, Any]:
    return payload()
