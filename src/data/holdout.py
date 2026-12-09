"""2025–2026 最終 holdout 的實體隔離與讀取保護。

研究程式（風險模型、診斷、檢查點）只能讀到 2024-12-31 以前的資料；
2025 年以後的列由 ingest 寫入 `data/holdout/`，不進 `data/clean_full/`。
唯一例外是以後的專用 holdout 驗證腳本，必須明確傳入 `allow_holdout=True`，
且只能對已選定的單一模型執行一次（見 `docs/HOLDOUT_PROTOCOL.md`）。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.config import PROJECT_ROOT

HOLDOUT_CONFIG = PROJECT_ROOT / "config" / "main.yaml"
DATE_COLUMNS = ("date", "revenue_month", "month", "signal_date", "entry_date")


class HoldoutAccessError(RuntimeError):
    """研究程式試圖讀取 2025–2026 holdout。"""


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


def assert_research_window(
    start: str | pd.Timestamp,
    end: str | pd.Timestamp,
    *,
    allow_holdout: bool = False,
) -> None:
    """擋下任何與 holdout 重疊的研究區間。

    一般研究只需 2013–2024；若 end 超過 2024-12-31 就直接失敗，
    避免「只多讀一天」變成事實上使用 holdout。
    """
    if allow_holdout:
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
        merged.to_parquet(path, index=False)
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
        research.to_parquet(path, index=False)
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
        payload: dict[str, Any] = {"dir": str(root), "tables": {}}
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
