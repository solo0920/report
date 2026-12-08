"""Barra-style 風險模型摘要 API（唯讀）。"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException

from src.config import PROJECT_ROOT

router = APIRouter()
RISK_DIR = PROJECT_ROOT / "reports" / "risk_v1"


@router.get("/api/risk")
def risk_summary() -> dict[str, Any]:
    path = RISK_DIR / "summary.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="尚未產生風險模型報告")
    payload = json.loads(path.read_text(encoding="utf-8"))
    report = RISK_DIR / "risk_report.md"
    if report.is_file():
        payload["report"] = report.read_text(encoding="utf-8")
    return payload
