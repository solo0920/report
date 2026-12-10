"""模型目錄 API：結構、公式、設計理由與最新驗收。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException

from src.config import PROJECT_ROOT
from src.data.readiness import evaluate

router = APIRouter()
CONFIG_PATH = PROJECT_ROOT / "config" / "models.yaml"


def _json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _status(metric: dict[str, Any], *, model_type: str, snapshot_ready: bool) -> tuple[str, str]:
    if not metric:
        return "unprocessed", "未執行"
    if model_type == "baseline":
        return "baseline", "基準"
    bias = float(metric.get("bias", 0))
    lower = float(metric.get("lower", 0))
    upper = float(metric.get("upper", 0))
    if not (lower <= bias <= upper):
        return "failed", "未通過"
    if not snapshot_ready:
        return "warn", "需注意"
    return "ok", "通過"


def payload() -> dict[str, Any]:
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.is_file() else {}
    entries = config.get("models", []) if isinstance(config, dict) else []
    review = _json(PROJECT_ROOT / "reports" / "data_quality" / "gap_review_summary.json")
    open_flags = int((review.get("by_decision", {}) or {}).get("open", 0))
    cards: list[dict[str, Any]] = []
    readiness_cache: dict[tuple[str | None, str], dict[str, Any]] = {}
    for entry in entries:
        report_rel = str(entry.get("report", ""))
        report_path = PROJECT_ROOT / report_rel
        report = _json(report_path)
        validation = report.get("validation", {}) or {}
        metric_name = str(entry.get("metric", "factor"))
        metric = validation.get(metric_name, {}) or {}
        snapshot_id = report.get("snapshot_id")
        key = (snapshot_id, report_rel)
        if key not in readiness_cache:
            readiness_cache[key] = evaluate(snapshot_id=snapshot_id, report=report_rel)
        readiness = readiness_cache[key]
        is_baseline = str(entry.get("type", "")) == "baseline"
        data_ready = bool(readiness.get("data_ready"))
        model_validated = None if is_baseline else bool(readiness.get("model_validated"))
        ready = False if is_baseline else bool(readiness.get("model_ready"))
        status, status_label = _status(
            metric, model_type=str(entry.get("type", "")), snapshot_ready=ready
        )
        rationale_path = PROJECT_ROOT / str(entry.get("rationale", ""))
        rationale = (
            rationale_path.read_text(encoding="utf-8")
            if rationale_path.is_file()
            else ""
        )
        limitations = list(entry.get("limitations", []) or [])
        if snapshot_id and not is_baseline and not data_ready:
            limitations.append("data_ready=false；樣本代表性未通過")
        if snapshot_id and not is_baseline and model_validated is False:
            limitations.append("model_validated=false；bias 未通過")
        if open_flags > 0 and entry.get("id") == "reduced_barra_v1":
            limitations.append(f"gap flags open {open_flags} 筆（預設排除）")
        cards.append(
            {
                "id": entry.get("id"),
                "name": entry.get("name"),
                "version": entry.get("version"),
                "type": entry.get("type"),
                "status": status,
                "status_label": status_label,
                "formula": entry.get("formula"),
                "factors": entry.get("factors", []),
                "inputs": entry.get("inputs", []),
                "limitations": limitations,
                "rationale": rationale,
                "report_path": str(report_path.relative_to(PROJECT_ROOT))
                if report_path.is_file()
                else str(entry.get("report", "")),
                "report_generated_at": report.get("generated_at"),
                "snapshot_id": snapshot_id,
                "snapshot_status": report.get("snapshot_status"),
                "data_ready": data_ready,
                "model_validated": model_validated,
                "model_ready": ready,
                "concept": entry.get("concept"),
                "formula_note": entry.get("formula_note"),
                "formula_hint": entry.get("formula_hint"),
                "formula_symbols": entry.get("formula_symbols", []),
                "use_cases": entry.get("use_cases", []),
                "metrics": {
                    "bias": metric.get("bias"),
                    "lower": metric.get("lower"),
                    "upper": metric.get("upper"),
                    "months": metric.get("months"),
                    "passed": (
                        float(metric.get("lower", 0))
                        <= float(metric.get("bias", 0))
                        <= float(metric.get("upper", 0))
                        if metric
                        else None
                    ),
                    "cap_bias": (validation.get("factor_cap", {}) or {}).get("bias"),
                    "random_median": (report.get("validation", {}) or {})
                    .get("random_portfolios", {})
                    .get("median"),
                    "ledoit_bias": (validation.get("ledoit_wolf", {}) or {}).get("bias"),
                    "historical_bias": (validation.get("historical", {}) or {}).get("bias"),
                    "mean_obs": report.get("mean_obs"),
                    "mean_r2": report.get("mean_r2"),
                    "specific_vol_median": report.get("specific_vol_median"),
                    "months_total": report.get("months"),
                },
            }
        )
    readiness = readiness_cache.get(
        (cards[0].get("snapshot_id"), str(entries[0].get("report", ""))) if cards and entries else (None, "")
    ) or {}
    return {
        "generated_at": report_generated_at(),
        "open_flags": open_flags,
        "models": cards,
        "readiness": readiness,
    }


def report_generated_at() -> str:
    from datetime import datetime

    return datetime.now().astimezone().isoformat(timespec="seconds")


@router.get("/api/models")
def models_summary() -> dict[str, Any]:
    return payload()


@router.get("/api/models/{model_id}/worked-example")
def worked_example(model_id: str) -> dict[str, Any]:
    """回傳指定模型的實際代入示例；資料由報告旁的 worked_example.json 提供。"""
    card = next((item for item in payload().get("models", []) if item.get("id") == model_id), None)
    if card is None:
        raise HTTPException(status_code=404, detail=f"未知模型：{model_id}")
    report_path = PROJECT_ROOT / str(card.get("report_path") or "")
    path = report_path.parent / "worked_example.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="此模型尚未產生實際代入示例")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail="實際代入示例無法讀取") from exc
    example = (data.get("models") or {}).get(model_id)
    if not example:
        raise HTTPException(status_code=404, detail="示例檔沒有此模型")
    return {
        "model_id": model_id,
        "generated_at": data.get("generated_at"),
        "snapshot_id": data.get("snapshot_id"),
        "industry_scheme": data.get("industry_scheme"),
        "example": example,
    }
