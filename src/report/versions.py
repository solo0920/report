"""研究結果版本（result version）管理。

`reports/` 是版本容器；每個版本一個子目錄，例如：
    reports/pilot_v0/            # 已凍結，不得覆寫
    reports/dev/                 # 預設開發輸出
    reports/pilot_v1_method/     # 未來方法修正版

網站與 API 以版本名稱讀取結果；研究程式預設寫入 `research.output_version`
（預設 `dev`），且拒絕寫入含 `MANIFEST.md` 的凍結版本。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.config import Config

_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class VersionError(ValueError):
    """結果版本不存在、名稱不合法，或試圖覆寫凍結版本。"""


def validate_version(version: str) -> str:
    """檢查版本名稱，避免路徑跳脫。"""
    value = str(version).strip()
    if not _VERSION_RE.fullmatch(value):
        raise VersionError(
            "版本名稱只能包含英文字母、數字、底線、點與連字號，且必須由英數字開頭"
        )
    return value


def base_dir(cfg: Config) -> Path:
    """結果版本容器目錄（config: paths.reports_dir）。"""
    return cfg.resolve_path("paths.reports_dir")


def version_dir(cfg: Config, version: str, *, must_exist: bool = False) -> Path:
    """回傳版本目錄；must_exist=True 時要求已有 research_summary.json。"""
    safe = validate_version(version)
    path = (base_dir(cfg) / safe).resolve()
    base = base_dir(cfg).resolve()
    if path.parent != base:
        raise VersionError(f"版本路徑不合法：{version}")
    if must_exist and not (path / "research_summary.json").is_file():
        raise VersionError(f"找不到結果版本：{version}")
    return path


def is_frozen(cfg: Config, version: str) -> bool:
    """有 MANIFEST.md 的版本視為凍結，不得作為輸出路徑。"""
    path = version_dir(cfg, version)
    return (path / "MANIFEST.md").is_file()


def default_version(cfg: Config) -> str:
    """網站／API 預設讀取的版本。"""
    return validate_version(str(cfg.get("research.default_result_version", "pilot_v0")))


def resolve_for_read(cfg: Config, version: str | None = None) -> tuple[str, Path]:
    """解析要讀取的版本，回傳 (version, path)，要求存在 research_summary.json。"""
    target = validate_version(version) if version else default_version(cfg)
    return target, version_dir(cfg, target, must_exist=True)


def output_version(cfg: Config) -> str:
    """研究程式預設寫入的版本。"""
    return validate_version(str(cfg.get("research.output_version", "dev")))


def output_dir(cfg: Config, version: str | None = None, *, create: bool = True) -> Path:
    """回傳可寫入的結果目錄；拒絕寫入凍結版本。"""
    target = validate_version(version) if version else output_version(cfg)
    path = version_dir(cfg, target)
    if target == "pilot_v0" or is_frozen(cfg, target):
        raise VersionError(f"{target} 已凍結，不得覆寫；請使用新的 output_version")
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def list_versions(cfg: Config) -> list[dict[str, Any]]:
    """列出所有含 research_summary.json 的版本，凍結版本優先。"""
    base = base_dir(cfg)
    if not base.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for path in base.iterdir():
        if not path.is_dir():
            continue
        summary_path = path / "research_summary.json"
        if not summary_path.is_file():
            continue
        generated_at = None
        universe = None
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            generated_at = summary.get("generated_at")
            universe = (summary.get("pilot") or {}).get("universe")
        except (json.JSONDecodeError, OSError):
            pass
        items.append(
            {
                "version": path.name,
                "frozen": (path / "MANIFEST.md").is_file(),
                "generated_at": generated_at,
                "universe": universe,
                "report_url": f"/reports/{path.name}/research_report.md",
            }
        )
    items.sort(key=lambda item: (not item["frozen"], item["version"]))
    return items
