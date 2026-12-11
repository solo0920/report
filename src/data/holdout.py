"""2025–2026 最終 holdout 的實體隔離與讀取保護。

研究程式（風險模型、診斷、檢查點）只能讀到 2024-12-31 以前的資料；
2025 年以後的列由 ingest 寫入 `data/holdout/`，不進 `data/clean_full/`。
唯一例外是以後的專用 holdout 驗證腳本，必須明確傳入 `allow_holdout=True`，
且只能對已選定的單一模型執行一次（見 `docs/HOLDOUT_PROTOCOL.md`）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.config import PROJECT_ROOT
from src.data.io import atomic_to_parquet

HOLDOUT_CONFIG = PROJECT_ROOT / "config" / "main.yaml"
HOLDOUT_RECORD = PROJECT_ROOT / "reports" / "holdout" / "run_record.json"
DEFAULT_MODEL_CONFIGS = (
    "config/main.yaml",
    "config/models.yaml",
    "config/model_readiness.yaml",
)
DATE_COLUMNS = ("date", "revenue_month", "month", "signal_date", "entry_date")


class HoldoutAccessError(RuntimeError):
    """研究程式試圖讀取 2025–2026 holdout。"""


class HoldoutAlreadyRunError(RuntimeError):
    """已有一次性 holdout 執行紀錄；不得重跑。"""


class HoldoutClaimError(RuntimeError):
    """無法建立 holdout claim（git 髒、設定缺檔等）。"""


def _config() -> dict[str, Any]:
    if not HOLDOUT_CONFIG.is_file():
        return {}
    return yaml.safe_load(HOLDOUT_CONFIG.read_text(encoding="utf-8")) or {}


def window() -> tuple[pd.Timestamp, pd.Timestamp]:
    """回傳 holdout 起訖；預設 2025-01-01 至 2026-12-31。"""
    section = (_config().get("data") or {}).get("holdout") or {}
    start = pd.Timestamp(section.get("start", "2025-01-01"))
    end = pd.Timestamp(section.get("end", "2026-12-31"))
    return start, end


def holdout_dir() -> Path:
    """holdout 專用目錄；不得被研究 loader 掃到。"""
    section = (_config().get("data") or {}).get("holdout") or {}
    path = Path(str(section.get("dir", "data/holdout"))).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def _git(*args: str) -> str | None:
    result = subprocess.run(
        ["git", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _git_state() -> tuple[str | None, bool]:
    commit = _git("rev-parse", "HEAD")
    status = _git("status", "--porcelain")
    return commit, bool(status)


def _record_git_path(record_path: Path) -> str | None:
    path = record_path if record_path.is_absolute() else PROJECT_ROOT / record_path
    return str(path.relative_to(PROJECT_ROOT)) if path.is_relative_to(PROJECT_ROOT) else None


def _git_has_record(record_path: Path) -> bool:
    relative = _record_git_path(record_path)
    if not relative:
        return False
    history = _git("log", "--all", "--format=%H", "--", relative)
    return bool(history)


def _is_ancestor(base: str, head: str) -> bool:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", base, head],
        cwd=PROJECT_ROOT,
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def _hash_configs(paths: tuple[str, ...]) -> tuple[str, list[str]]:
    digest = hashlib.sha256()
    used: list[str] = []
    for item in paths:
        path = Path(item)
        path = path if path.is_absolute() else PROJECT_ROOT / path
        if not path.is_file():
            raise HoldoutClaimError(f"模型設定檔不存在：{path}")
        label = str(path.relative_to(PROJECT_ROOT)) if path.is_relative_to(PROJECT_ROOT) else str(path)
        digest.update(label.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        used.append(label)
    return digest.hexdigest(), used


def _snapshot_data_hash(snapshot_id: str) -> str | None:
    path = PROJECT_ROOT / "data" / "snapshots" / "clean_full" / snapshot_id / "manifest.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("data_hash")
    except (OSError, json.JSONDecodeError):
        return None


def _write_record(path: Path, payload: dict[str, Any], *, exclusive: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | (os.O_EXCL if exclusive else os.O_TRUNC)
    try:
        handle = os.open(path, flags, 0o644)
    except FileExistsError as exc:
        raise HoldoutAlreadyRunError(
            f"已有 holdout 執行紀錄：{path}；一次性驗證不得重跑。"
        ) from exc
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def void_holdout_run(
    run_id: str,
    *,
    reason: str,
    approved_by: str,
    no_results_confirmed: bool,
    output_paths: tuple[str, ...] = (),
    record_path: Path = HOLDOUT_RECORD,
) -> dict[str, Any]:
    """技術性失敗且尚未產生任何結果時，將 claim 標為 void。

    這是唯一不消耗一次性機會的例外；必須明確確認沒有輸出任何績效數字，
    並留下理由與簽核人。已 completed／failed 的紀錄不得 void。
    """
    record = load_holdout_record(record_path)
    if not record:
        raise HoldoutAccessError(f"找不到 holdout 紀錄：{record_path}")
    if record.get("run_id") != run_id:
        raise HoldoutAccessError("holdout run_id 不符")
    if record.get("status") not in {"claimed", "running"}:
        raise HoldoutClaimError(
            f"狀態為 {record.get('status')}；只有尚未產生結果的 claimed／running 可 void。"
        )
    if not reason.strip() or not approved_by.strip():
        raise HoldoutClaimError("void 必須註明理由與簽核人。")
    if not no_results_confirmed:
        raise HoldoutClaimError("void 必須明確確認尚未輸出任何績效數字。")
    existing = [
        item
        for item in output_paths
        if (Path(item) if Path(item).is_absolute() else PROJECT_ROOT / item).exists()
    ]
    if existing:
        raise HoldoutClaimError(f"已有輸出檔案，不得 void：{', '.join(existing)}")
    record_hash = hashlib.sha256(record_path.read_bytes()).hexdigest()
    record.update(
        {
            "status": "void",
            "voided_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "void_reason": reason,
            "void_approved_by": approved_by,
            "no_results_confirmed": True,
        }
    )
    _write_record(record_path, record, exclusive=False)
    log_path = record_path.parent / "void_log.json"
    entries = []
    if log_path.is_file():
        try:
            loaded = json.loads(log_path.read_text(encoding="utf-8"))
            entries = loaded if isinstance(loaded, list) else []
        except (OSError, json.JSONDecodeError):
            entries = []
    entries.append(
        {
            "run_id": run_id,
            "voided_at": record["voided_at"],
            "reason": reason,
            "approved_by": approved_by,
            "no_results_confirmed": True,
            "record_sha256_before_void": record_hash,
        }
    )
    log_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def claim_holdout_run(
    *,
    snapshot_id: str,
    model_configs: tuple[str, ...] = DEFAULT_MODEL_CONFIGS,
    record_path: Path = HOLDOUT_RECORD,
    allow_dirty: bool = False,
    note: str = "",
) -> dict[str, Any]:
    """在讀取 holdout 前建立一次性紀錄；已有紀錄直接拒絕。

    claim 必須在 `load_risk_data(allow_holdout=True)` 之前呼叫；紀錄含
    模型設定雜湊、git commit、snapshot ID 與時間，事後可驗證。
    """
    existing = load_holdout_record(record_path)
    if existing and existing.get("status") == "void":
        if not (existing.get("no_results_confirmed") and existing.get("void_approved_by")):
            raise HoldoutAlreadyRunError(
                f"已有 holdout 紀錄但 void 欄位不完整：{record_path}"
            )
        archive = record_path.with_name(f"run_record.{existing['run_id']}.void.json")
        if archive.exists():
            raise HoldoutAlreadyRunError(f"void 紀錄已存在：{archive}")
        record_path.replace(archive)
    elif record_path.exists() or _git_has_record(record_path):
        raise HoldoutAlreadyRunError(
            f"已有 holdout 執行紀錄：{record_path}；一次性驗證不得重跑。"
        )
    commit, dirty = _git_state()
    if not commit:
        raise HoldoutClaimError("無法取得 git commit；holdout 驗證必須在 git repo 內執行。")
    if dirty and not allow_dirty:
        raise HoldoutClaimError(
            "git working tree 有未提交變更；先 commit 再 claim holdout，確保結果可追溯。"
        )
    config_hash, config_files = _hash_configs(model_configs)
    holdout_start, holdout_end = window()
    run_id = uuid.uuid4().hex
    payload = {
        "run_id": run_id,
        "status": "claimed",
        "claimed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": commit,
        "git_dirty_at_claim": dirty,
        "model_config_sha256": config_hash,
        "model_config_files": config_files,
        "snapshot_id": snapshot_id,
        "snapshot_data_hash": _snapshot_data_hash(snapshot_id),
        "holdout_start": holdout_start.date().isoformat(),
        "holdout_end": holdout_end.date().isoformat(),
        "note": note or "one-shot final holdout; rerun forbidden",
    }
    _write_record(record_path, payload, exclusive=True)
    return payload


def load_holdout_record(record_path: Path = HOLDOUT_RECORD) -> dict[str, Any] | None:
    if not record_path.is_file():
        return None
    try:
        payload = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def verify_holdout_claim(
    run_id: str,
    *,
    record_path: Path = HOLDOUT_RECORD,
    check_code: bool = True,
) -> dict[str, Any]:
    """確認 run_id 的 claim 存在、尚未完成，且程式與設定未變。"""
    record = load_holdout_record(record_path)
    if not record:
        raise HoldoutAccessError(
            f"找不到 holdout claim：{record_path}；先 claim 才能讀 2025–2026。"
        )
    if record.get("run_id") != run_id:
        raise HoldoutAccessError("holdout run_id 不符；不得用其他 run 的 claim 讀資料。")
    if record.get("status") not in {"claimed", "running"}:
        raise HoldoutAlreadyRunError(
            f"holdout 紀錄狀態為 {record.get('status')}；一次性驗證不得重跑。"
        )
    if check_code:
        base = str(record.get("git_commit") or "")
        head = _git("rev-parse", "HEAD")
        if not base or not head or not _is_ancestor(base, head):
            raise HoldoutClaimError("git commit 與 claim 紀錄不符；不得在事後改程式重跑。")
        changed = _git("diff", "--name-only", f"{base}..{head}") or ""
        record_git_path = _record_git_path(record_path)
        unexpected = [
            line
            for line in changed.splitlines()
            if line
            and line != record_git_path
            and line != "reports/holdout/void_log.json"
            and not (
                line.startswith("reports/holdout/run_record.")
                and line.endswith(".void.json")
            )
        ]
        if unexpected:
            raise HoldoutClaimError(
                "claim 之後有非紀錄檔的 commit 變更："
                + ", ".join(unexpected[:5])
                + "；不得在事後改程式或設定重跑。"
            )
        config_hash, _ = _hash_configs(tuple(record.get("model_config_files") or ()))
        if config_hash != record.get("model_config_sha256"):
            raise HoldoutClaimError("模型設定與 claim 紀錄不符；不得在事後改參數重跑。")
    return record


def mark_holdout_status(
    run_id: str,
    status: str,
    *,
    result: dict[str, Any] | None = None,
    record_path: Path = HOLDOUT_RECORD,
) -> dict[str, Any]:
    """更新 claim 狀態；只寫同一份紀錄，不產生第二次 claim。"""
    record = load_holdout_record(record_path)
    if not record:
        raise HoldoutAccessError(f"找不到 holdout 紀錄：{record_path}")
    if record.get("run_id") != run_id:
        raise HoldoutAccessError("holdout run_id 不符")
    record["status"] = status
    record["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    if result is not None:
        record["result"] = result
    _write_record(record_path, record, exclusive=False)
    return record


def assert_research_window(
    start: str | pd.Timestamp,
    end: str | pd.Timestamp,
    *,
    allow_holdout: bool = False,
    holdout_run_id: str | None = None,
    record_path: Path = HOLDOUT_RECORD,
) -> None:
    """擋下任何與 holdout 重疊的研究區間。

    一般研究只需 2013–2024；若 end 超過 2024-12-31 就直接失敗，
    避免「只多讀一天」變成事實上使用 holdout。
    """
    if allow_holdout:
        if not holdout_run_id:
            raise HoldoutAccessError(
                "allow_holdout=True 需要先 claim_holdout_run() 並傳入 holdout_run_id。"
            )
        record = verify_holdout_claim(holdout_run_id, record_path=record_path)
        fixed_end = record.get("holdout_end")
        if not fixed_end:
            raise HoldoutAccessError("holdout claim 沒有固定結束日；不得讀取。")
        if pd.Timestamp(end) > pd.Timestamp(fixed_end):
            raise HoldoutAccessError(
                f"holdout 結束日已在 claim 時固定為 {fixed_end}；"
                f"不得延伸到 {pd.Timestamp(end).date()}。"
            )
        return
    holdout_start, _ = window()
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    if start_ts >= holdout_start or end_ts >= holdout_start:
        raise HoldoutAccessError(
            f"研究區間 {start_ts.date()}–{end_ts.date()} 與 holdout "
            f"{holdout_start.date()} 起重疊；風險模型與診斷只能使用 2024-12-31 以前，"
            "2025–2026 僅能由專用 holdout 驗證腳本讀取。"
        )


def _date_column(frame: pd.DataFrame) -> str | None:
    for column in DATE_COLUMNS:
        if column in frame.columns:
            return column
    return None


def split_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """把單一資料表切成 research（< holdout）與 holdout 兩份。"""
    if frame.empty:
        return frame.copy(), frame.iloc[0:0].copy()
    column = _date_column(frame)
    if column is None:
        return frame.copy(), frame.iloc[0:0].copy()
    dates = pd.to_datetime(frame[column], errors="coerce")
    holdout_start, _ = window()
    mask = dates >= holdout_start
    research = frame.loc[~mask].reset_index(drop=True)
    holdout = frame.loc[mask].reset_index(drop=True)
    return research, holdout


def _dedupe_keys(name: str, frame: pd.DataFrame) -> list[str]:
    keys = ["stock_id"]
    if "date" in frame.columns:
        keys.append("date")
    elif "revenue_month" in frame.columns:
        keys.append("revenue_month")
    elif name == "benchmark_index" and "date" in frame.columns:
        keys.append("date")
    return [key for key in keys if key in frame.columns]


def write_holdout_tables(
    holdout_root: Path,
    tables: dict[str, pd.DataFrame],
) -> dict[str, int]:
    """寫出 holdout 資料；與既有 holdout 合併，避免增量批次覆蓋舊檔。"""
    holdout_root.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for name, fresh in tables.items():
        if fresh.empty:
            continue
        path = holdout_root / f"{name}.parquet"
        if path.is_file():
            existing = pd.read_parquet(path)
            merged = pd.concat([existing, fresh], ignore_index=True)
            keys = _dedupe_keys(name, merged)
            if keys:
                merged = merged.drop_duplicates(subset=keys, keep="last")
        else:
            merged = fresh.copy()
        atomic_to_parquet(merged, path)
        counts[name] = len(fresh)
        print(f"  wrote holdout {path} (+{len(fresh):,} rows)", flush=True)
    return counts


def split_clean_dir(clean_dir: Path, *, holdout_root: Path | None = None) -> dict[str, Any]:
    """把既有 clean 目錄中 2025+ 的列搬到 holdout，clean 只留研究期間。"""
    target = holdout_root or holdout_dir() / clean_dir.name
    target.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {"clean_dir": str(clean_dir), "holdout_dir": str(target), "tables": {}}
    for path in sorted(clean_dir.glob("*.parquet")):
        frame = pd.read_parquet(path)
        research, holdout = split_frame(frame)
        if holdout.empty:
            summary["tables"][path.name] = {"holdout_rows": 0, "research_rows": len(research)}
            continue
        write_holdout_tables(target, {path.stem: holdout})
        atomic_to_parquet(research, path)
        summary["tables"][path.name] = {
            "holdout_rows": len(holdout),
            "research_rows": len(research),
            "holdout_min": str(pd.to_datetime(holdout[_date_column(holdout)]).min()),
            "holdout_max": str(pd.to_datetime(holdout[_date_column(holdout)]).max()),
        }
        print(
            f"  {path.name}: research {len(research):,} / holdout {len(holdout):,}",
            flush=True,
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="2025–2026 holdout 隔離工具")
    sub = parser.add_subparsers(dest="command", required=True)
    split = sub.add_parser("split", help="把 clean 目錄中的 2025+ 列搬到 holdout")
    split.add_argument("--dir", action="append", default=[], help="clean 目錄，可重複")
    split.add_argument("--dry-run", action="store_true")
    sub.add_parser("status", help="顯示 holdout 目錄與各表日期範圍")
    args = parser.parse_args()
    if args.command == "status":
        root = holdout_dir()
        payload: dict[str, Any] = {"dir": str(root), "tables": {}, "run_record": None}
        record = load_holdout_record()
        if record:
            payload["run_record"] = {
                key: record.get(key)
                for key in (
                    "run_id",
                    "status",
                    "claimed_at",
                    "git_commit",
                    "snapshot_id",
                    "model_config_sha256",
                )
            }
        for path in sorted(root.glob("**/*.parquet")):
            frame = pd.read_parquet(path)
            column = _date_column(frame)
            key = f"{path.parent.name}/{path.stem}" if path.parent != root else path.stem
            payload["tables"][key] = {
                "rows": len(frame),
                "min": str(pd.to_datetime(frame[column]).min()) if column else None,
                "max": str(pd.to_datetime(frame[column]).max()) if column else None,
            }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    dirs = args.dir or ["data/clean_full"]
    for item in dirs:
        clean_dir = PROJECT_ROOT / item
        if not clean_dir.is_dir():
            print(f"skip: {clean_dir} 不存在")
            continue
        if args.dry_run:
            for path in sorted(clean_dir.glob("*.parquet")):
                _, holdout = split_frame(pd.read_parquet(path))
                print(f"{path.name}: {len(holdout):,} holdout rows")
            continue
        summary = split_clean_dir(clean_dir)
        print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()


READINESS_CONFIG = PROJECT_ROOT / "config" / "model_readiness.yaml"


def holdout_thresholds() -> dict[str, Any]:
    """讀取最終 holdout 的預先登記門檻。"""
    if not READINESS_CONFIG.is_file():
        raise HoldoutClaimError(f"缺少 {READINESS_CONFIG}")
    payload = yaml.safe_load(READINESS_CONFIG.read_text(encoding="utf-8")) or {}
    section = payload.get("holdout")
    if not isinstance(section, dict):
        raise HoldoutClaimError("config/model_readiness.yaml 缺少 holdout 區段")
    return section


def decide_holdout(
    *,
    months: int,
    bias: float,
    ledoit_bias: float,
    mae: float,
    ledoit_mae: float,
    male: float,
    ledoit_male: float,
) -> dict[str, Any]:
    """依預先登記規則判定 holdout；不提供事後調整參數。

    回傳的 `passed` 必須全部為 true；任何一項失敗都不得重跑 holdout
    或回頭調整模型。`next_step` 固定寫死，避免結果出來後才討論標準。
    """
    thresholds = holdout_thresholds()
    expected_months = int(thresholds.get("months_expected", 23))
    lower = float(thresholds.get("bias_lower", 0.71))
    upper = float(thresholds.get("bias_upper", 1.29))
    bias_gap = float(thresholds.get("max_abs_bias_gap_vs_ledoit", 0.05))
    mae_tolerance = float(thresholds.get("max_mae_increase_ratio", 0.10))
    male_tolerance = float(thresholds.get("max_male_increase_ratio", 0.10))
    checks = [
        {
            "id": "months",
            "label": "holdout 月數",
            "value": months,
            "threshold": expected_months,
            "pass": months >= expected_months,
        },
        {
            "id": "bias_interval",
            "label": "bias 在 23 個月近似區間",
            "value": bias,
            "threshold": [lower, upper],
            "pass": lower <= bias <= upper,
        },
        {
            "id": "bias_vs_ledoit",
            "label": "bias 離 1 的距離不劣於 Ledoit-Wolf",
            "value": abs(bias - 1) - abs(ledoit_bias - 1),
            "threshold": bias_gap,
            "pass": abs(bias - 1) <= abs(ledoit_bias - 1) + bias_gap + 1e-12,
        },
        {
            "id": "mae_vs_ledoit",
            "label": "MAE 相對 Ledoit-Wolf 不增加",
            "value": mae / ledoit_mae if ledoit_mae else float("inf"),
            "threshold": 1 + mae_tolerance,
            "pass": bool(ledoit_mae) and mae <= ledoit_mae * (1 + mae_tolerance),
        },
        {
            "id": "male_vs_ledoit",
            "label": "MALE 相對 Ledoit-Wolf 不增加",
            "value": male / ledoit_male if ledoit_male else float("inf"),
            "threshold": 1 + male_tolerance,
            "pass": bool(ledoit_male) and male <= ledoit_male * (1 + male_tolerance),
        },
    ]
    passed = all(item["pass"] for item in checks)
    return {
        "passed": passed,
        "verdict": "holdout_no_obvious_bias" if passed else "not_validated",
        "checks": checks,
        "next_step": (
            "可列為 research candidate；仍需 data_ready 與 model_validated，且不得重跑 holdout。"
            if passed
            else "保留現行 baseline 或退役模型；不得因 holdout 結果調參或重跑。"
        ),
    }
