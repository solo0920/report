"""Clean 資料快照：手動凍結、manifest 與可重現版本。

第一版只做手動凍結。自動保留策略待 Pipeline 稳定後再加。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow.parquet as pq

from src.config import PROJECT_ROOT

SNAPSHOT_ROOT = PROJECT_ROOT / "data" / "snapshots" / "clean_full"
GOVERNANCE_FILES = ("shareholding.parquet", "corporate_actions.parquet")
CLEAN_FILES = (
    "daily_prices.parquet",
    "monthly_revenue.parquet",
    "institutional_flows.parquet",
    "daily_valuation.parquet",
    "security_master.parquet",
    "benchmark_index.parquet",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
    path = PROJECT_ROOT / "config" / "main.yaml"
    return _sha256(path) if path.is_file() else "unknown"


def _date_range(path: Path, column: str) -> dict[str, str | None]:
    try:
        values = pd.read_parquet(path, columns=[column])[column].dropna()
    except (OSError, ValueError, KeyError):
        return {"min": None, "max": None}
    if values.empty:
        return {"min": None, "max": None}
    return {"min": str(values.min()), "max": str(values.max())}


def _table_info(path: Path) -> dict[str, Any]:
    parquet = pq.ParquetFile(path)
    columns = list(parquet.schema.names)
    info: dict[str, Any] = {
        "name": path.name,
        "path": str(path.relative_to(path.parents[1])),
        "bytes": path.stat().st_size,
        "sha256": _sha256(path),
        "rows": int(parquet.metadata.num_rows),
        "columns": columns,
    }
    if "date" in columns:
        info["date_range"] = _date_range(path, "date")
    elif "revenue_month" in columns:
        info["date_range"] = _date_range(path, "revenue_month")
    elif "event_date" in columns:
        info["date_range"] = _date_range(path, "event_date")
    return info


def _stock_count(path: Path) -> int:
    if not path.is_file():
        return 0
    try:
        frame = pd.read_parquet(path, columns=["stock_id"])
    except (OSError, ValueError, KeyError):
        return 0
    return int(frame["stock_id"].astype(str).nunique())


def _review() -> dict[str, Any]:
    path = PROJECT_ROOT / "reports" / "data_quality" / "gap_review_summary.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {
        "by_decision": payload.get("by_decision", {}),
        "open_unexplained": (payload.get("by_decision", {}) or {}).get("open", 0),
    }


def _quality() -> dict[str, Any]:
    path = PROJECT_ROOT / "reports" / "risk_v1" / "action_reconciliation.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {
        "abnormal_count": payload.get("abnormal_count"),
        "abnormal_stocks": payload.get("abnormal_stocks"),
        "residual_action_jumps": len(payload.get("residual_action_jumps", [])),
    }


def _coverage_counts(path: Path) -> dict[str, int]:
    if not path.is_file():
        return {"checked": 0, "ok": 0, "rate_limited": 0, "skipped": 0}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"checked": 0, "ok": 0, "rate_limited": 0, "skipped": 0}
    stocks = payload.get("stocks", {})
    if not isinstance(stocks, dict):
        return {"checked": 0, "ok": 0, "rate_limited": 0, "skipped": 0}
    counts = {"checked": len(stocks), "ok": 0, "rate_limited": 0, "skipped": 0}
    for item in stocks.values():
        status = str(item.get("status", ""))
        if status in counts:
            counts[status] += 1
    return counts


def _coverage(clean_dir: Path) -> dict[str, Any]:
    master = clean_dir / "security_master.parquet"
    stocks = _stock_count(master)
    shares = PROJECT_ROOT / "data" / "clean" / "shareholding.parquet"
    actions = PROJECT_ROOT / "data" / "clean" / "corporate_actions.parquet"
    candidates = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    total = 0
    if candidates.is_file():
        total = int(pd.read_csv(candidates, usecols=["stock_id"]).shape[0])
    shares_coverage = _coverage_counts(
        PROJECT_ROOT / "data" / "clean" / "shareholding_coverage.json"
    )
    actions_coverage = _coverage_counts(
        PROJECT_ROOT / "data" / "clean" / "corporate_actions_coverage.json"
    )
    return {
        "universe_total": total,
        "clean_full_stocks": stocks,
        "shareholding_stocks": _stock_count(shares),
        "shareholding_missing": max(0, stocks - _stock_count(shares)),
        "shareholding_coverage": shares_coverage,
        "corporate_action_rows": int(
            pd.read_parquet(actions).shape[0] if actions.is_file() else 0
        ),
        "corporate_action_stocks": _stock_count(actions),
        "corporate_action_coverage": actions_coverage,
    }


def _copy_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def freeze(
    clean_dir: Path,
    *,
    label: str,
    status: str = "complete",
    note: str = "",
    model_ready: bool = False,
    output_root: Path = SNAPSHOT_ROOT,
) -> dict[str, Any]:
    """建立不可變快照；回傳 manifest。"""
    clean_dir = clean_dir.resolve()
    if not (clean_dir / "daily_prices.parquet").is_file():
        raise FileNotFoundError(f"{clean_dir} 缺少 daily_prices.parquet")
    if status not in {"complete", "incomplete"}:
        raise ValueError("status 必須是 complete 或 incomplete")

    files: list[dict[str, Any]] = []
    hashes: list[str] = []
    for name in CLEAN_FILES:
        path = clean_dir / name
        if not path.is_file():
            continue
        info = _table_info(path)
        files.append(info)
        hashes.append(f"{name}:{info['sha256']}")
    governance: list[dict[str, Any]] = []
    for name in GOVERNANCE_FILES:
        path = clean_dir / name
        if not path.is_file():
            path = clean_dir / "governance" / name
        if not path.is_file():
            path = PROJECT_ROOT / "data" / "clean" / name
        if not path.is_file():
            continue
        info = _table_info(path)
        info["path"] = f"governance/{name}"
        governance.append(info)
        hashes.append(f"{name}:{info['sha256']}")

    data_hash = hashlib.sha256("\n".join(sorted(hashes)).encode("utf-8")).hexdigest()
    now = datetime.now().astimezone()
    snapshot_id = f"clean_full-{now:%Y%m%dT%H%M%S}{now:%z}-{data_hash[:8]}"
    target = output_root / snapshot_id
    if target.exists():
        raise FileExistsError(f"快照已存在：{target}")

    for info in files:
        _copy_file(clean_dir / info["name"], target / info["name"])
    for info in governance:
        source = clean_dir / info["name"]
        if not source.is_file():
            source = clean_dir / "governance" / info["name"]
        if not source.is_file():
            source = PROJECT_ROOT / "data" / "clean" / info["name"]
        _copy_file(source, target / "governance" / info["name"])

    manifest = {
        "schema_version": 1,
        "snapshot_id": snapshot_id,
        "label": label,
        "status": status,
        "model_ready": model_ready,
        "note": note,
        "created_at": now.isoformat(timespec="seconds"),
        "frozen": True,
        "frozen_at": now.isoformat(timespec="seconds"),
        "frozen_reason": note or label,
        "source_clean_dir": str(clean_dir),
        "git_commit": _git_commit(),
        "config_hash": _config_hash(),
        "data_hash": data_hash,
        "files": files,
        "governance": governance,
        "coverage": _coverage(clean_dir),
        "quality": _quality(),
        "review": _review(),
    }
    target.mkdir(parents=True, exist_ok=True)
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (target / "README.md").write_text(
        "\n".join(
            [
                f"# Snapshot {snapshot_id}",
                "",
                f"- label：{label}",
                f"- status：**{status}**",
                f"- created_at：{manifest['created_at']}",
                f"- data_hash：`{data_hash}`",
                f"- git_commit：`{manifest['git_commit']}`",
                f"- note：{note or '—'}",
                "",
                "此目錄由 `python -m src.data.snapshot freeze` 建立；資料不可變。",
                "若 status=incomplete，代表 coverage／治理資料尚未補齊，不可作模型基準。",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return manifest


def latest_manifest() -> dict[str, Any] | None:
    """回傳最新快照 manifest；沒有快照時回傳 None。"""
    if not SNAPSHOT_ROOT.is_dir():
        return None
    candidates = sorted(
        (path for path in SNAPSHOT_ROOT.iterdir() if path.is_dir()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for path in candidates:
        manifest = path / "manifest.json"
        if manifest.is_file():
            try:
                return json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
    return None


def list_snapshots() -> list[dict[str, Any]]:
    """列出所有快照的摘要。"""
    if not SNAPSHOT_ROOT.is_dir():
        return []
    rows: list[dict[str, Any]] = []
    for path in sorted(SNAPSHOT_ROOT.iterdir(), reverse=True):
        manifest = path / "manifest.json"
        if not manifest.is_file():
            continue
        try:
            payload = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        rows.append(
            {
                "snapshot_id": payload.get("snapshot_id", path.name),
                "label": payload.get("label"),
                "status": payload.get("status"),
                "created_at": payload.get("created_at"),
                "data_hash": payload.get("data_hash"),
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean 資料快照")
    sub = parser.add_subparsers(dest="command", required=True)
    freeze_parser = sub.add_parser("freeze", help="建立並凍結快照")
    freeze_parser.add_argument("--clean-dir", default="data/clean_full")
    freeze_parser.add_argument("--label", required=True)
    freeze_parser.add_argument(
        "--status", choices=["complete", "incomplete"], default="complete"
    )
    freeze_parser.add_argument("--note", default="")
    freeze_parser.add_argument(
        "--model-ready",
        action="store_true",
        help="標記此 snapshot 可作模型基準（需 data complete 且 review 無 open flags）",
    )
    list_parser = sub.add_parser("list", help="列出快照")
    list_parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.command == "freeze":
        manifest = freeze(
            Path(args.clean_dir),
            label=args.label,
            status=args.status,
            note=args.note,
            model_ready=args.model_ready,
        )
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return
    rows = list_snapshots()
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for row in rows:
            print(
                f"{row['snapshot_id']}  {row['status']}  "
                f"{row['label']}  {row['data_hash'][:8]}"
            )


if __name__ == "__main__":
    main()
