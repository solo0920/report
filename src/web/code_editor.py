"""指標／策略程式碼檢視與本機草稿。

支援語言：
- Python：內建策略／指標原始碼（本機回測引擎）。
- Pine Script：TradingView 對照範本；本機不執行。
- PowerLanguage：MultiCharts 對照範本；本機不執行。

安全邊界：
- 內建原始碼唯讀。
- 草稿只寫入 `config/code_drafts/`，永遠不會被 import 或執行。
- 不接受任意路徑；kind/key 必須在 registry 中。
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from src.indicators.technical import bollinger, ema_clouds, kd, macd, pivot_points, rsi, sma
from src.strategies.library import generate_signals, strategy_specs

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DRAFT_DIR = PROJECT_ROOT / "config" / "code_drafts"
TEMPLATE_DIRS = {
    "pine": PROJECT_ROOT / "config" / "pine_templates",
    "powerlanguage": PROJECT_ROOT / "config" / "powerlanguage_templates",
}
EXTENSIONS = {"python": "py", "pine": "pine", "powerlanguage": "pl"}
LANGUAGE_LABELS = {
    "python": "Python",
    "pine": "Pine Script",
    "powerlanguage": "PowerLanguage",
}
SUPPORTED_LANGUAGES = tuple(EXTENSIONS)

router = APIRouter()

INDICATOR_SOURCES: dict[str, tuple[str, Callable[..., Any], str]] = {
    "sma": ("SMA 簡單移動平均", sma, "src/indicators/technical.py"),
    "bollinger": ("布林通道", bollinger, "src/indicators/technical.py"),
    "ema_clouds": ("Ripster EMA Clouds", ema_clouds, "src/indicators/technical.py"),
    "kd": ("KD 隨機指標", kd, "src/indicators/technical.py"),
    "rsi": ("RSI 相對強弱指標", rsi, "src/indicators/technical.py"),
    "macd": ("MACD", macd, "src/indicators/technical.py"),
    "volume_ma": ("成交量均線（使用 SMA）", sma, "src/indicators/technical.py"),
    "pivots": ("波段高低點", pivot_points, "src/indicators/technical.py"),
}


class DraftRequest(BaseModel):
    source: str


def _draft_path(language: str, kind: str, key: str) -> Path:
    extension = EXTENSIONS.get(language, "txt")
    return DRAFT_DIR / f"{language}_{kind}_{key}.{extension}"


def _template_path(kind: str, key: str, language: str) -> Path:
    directory = TEMPLATE_DIRS.get(language)
    if directory is None:
        raise HTTPException(status_code=404, detail="不支援的程式碼語言")
    return directory / f"{kind}_{key}.{EXTENSIONS[language]}"


def _validate(kind: str, key: str, language: str) -> tuple[str, str, str]:
    if language not in SUPPORTED_LANGUAGES:
        raise HTTPException(status_code=404, detail="不支援的程式碼語言")
    if kind == "indicator":
        item = INDICATOR_SOURCES.get(key)
        if item is None:
            raise HTTPException(status_code=404, detail="未知指標")
        title = item[0]
        python_source = inspect.getsource(item[1])
        python_path = item[2]
    elif kind == "strategy":
        specs = {spec.key: spec for spec in strategy_specs()}
        if key not in specs:
            raise HTTPException(status_code=404, detail="未知策略")
        title = specs[key].label
        python_source = inspect.getsource(generate_signals)
        python_path = "src/strategies/library.py"
    else:
        raise HTTPException(status_code=404, detail="未知程式碼類型")

    if language == "python":
        return title, python_source, python_path
    template = _template_path(kind, key, language)
    if not template.is_file():
        raise HTTPException(status_code=404, detail=f"{LANGUAGE_LABELS[language]} 範本不存在")
    return title, template.read_text(encoding="utf-8"), str(template.relative_to(PROJECT_ROOT))


@router.get("/api/code/{kind}/{key}")
def code_view(
    kind: str,
    key: str,
    language: str = Query("python", pattern="^(python|pine|powerlanguage)$"),
) -> dict[str, Any]:
    """內建原始碼與目前草稿。"""
    title, source, path = _validate(kind, key, language)
    draft_path = _draft_path(language, kind, key)
    draft = draft_path.read_text(encoding="utf-8") if draft_path.is_file() else None
    executable = language == "python"
    return {
        "kind": kind,
        "key": key,
        "title": title,
        "path": path,
        "language": language,
        "language_label": LANGUAGE_LABELS[language],
        "supported_languages": [
            {"key": value, "label": LANGUAGE_LABELS[value]} for value in SUPPORTED_LANGUAGES
        ],
        "source": source,
        "draft": draft,
        "editable": True,
        "executable": executable,
        "note": (
            "Python 版本是本機回測引擎；草稿不會自動執行。"
            if executable
            else f"{LANGUAGE_LABELS[language]} 只供檢視／編輯／保存，本機不執行；"
            "回測請使用 Python 版本。"
        ),
    }


@router.post("/api/code/{kind}/{key}/draft")
def save_draft(
    kind: str,
    key: str,
    payload: DraftRequest,
    language: str = Query("python", pattern="^(python|pine|powerlanguage)$"),
) -> dict[str, Any]:
    _validate(kind, key, language)
    if len(payload.source) > 200_000:
        raise HTTPException(status_code=400, detail="草稿過大")
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    path = _draft_path(language, kind, key)
    path.write_text(payload.source, encoding="utf-8")
    return {"saved": True, "path": str(path.relative_to(PROJECT_ROOT)), "executed": False}


@router.delete("/api/code/{kind}/{key}/draft")
def delete_draft(
    kind: str,
    key: str,
    language: str = Query("python", pattern="^(python|pine|powerlanguage)$"),
) -> dict[str, Any]:
    _validate(kind, key, language)
    path = _draft_path(language, kind, key)
    path.unlink(missing_ok=True)
    return {"deleted": True}
