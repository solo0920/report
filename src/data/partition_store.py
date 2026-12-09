"""日頻資料的 Parquet base + current 儲存層。

- `base.parquet`：所有已結束月份，zstd，依 date, stock_id 排序。
- `current.parquet`：當月資料，snappy，每日重寫。
- 月初 compact：重建 base，將上個月納入；current 只留當月。

這個儲存層是衍生層，不取代 `data/clean_full`／`data/holdout`；
研究與 holdout 隔離仍由原有 loader 控制。
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT, load_config

DATASETS: dict[str, str] = {
    "daily_prices": "date",
    "daily_valuation": "date",
    "institutional_flows": "date",
    "monthly_revenue": "revenue_month",
    "benchmark_index": "date",
}
KEYS: dict[str, tuple[str, ...]] = {
    "daily_prices": ("stock_id", "date"),
    "daily_valuation": ("stock_id", "date"),
    "institutional_flows": ("stock_id", "date"),
    "monthly_revenue": ("stock_id", "revenue_month"),
    "benchmark_index": ("date",),
}
COMPLETE_COMPRESSION = "zstd"
CURRENT_COMPRESSION = "snappy"


def _root() -> Path:
    path = Path(str(load_config().get("data.parquet_dir", "data/parquet"))).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def _sources() -> list[Path]:
    return [
        PROJECT_ROOT / "data" / "clean_full",
        PROJECT_ROOT / "data" / "holdout" / "clean_full",
    ]


def _read(name: str) -> pd.DataFrame:
    frames = []
    for root in _sources():
        path = root / f"{name}.parquet"
        if path.is_file():
            frames.append(pd.read_parquet(path))
    if not frames:
        return pd.DataFrame()
    frame = pd.concat(frames, ignore_index=True)
    keys = [key for key in KEYS[name] if key in frame.columns]
    if keys:
        frame = frame.drop_duplicates(subset=keys, keep="last")
    return frame.reset_index(drop=True)


def _atomic_parquet(frame: pd.DataFrame, path: Path, compression: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    frame.to_parquet(tmp, index=False, compression=compression)
    os.replace(tmp, path)


def _month(frame: pd.DataFrame, column: str) -> pd.Series:
    return pd.to_datetime(frame[column], errors="coerce").dt.to_period("M")


def _sort(frame: pd.DataFrame, name: str) -> pd.DataFrame:
    columns = [key for key in ("date", "revenue_month", "stock_id") if key in frame.columns]
    return frame.sort_values(columns).reset_index(drop=True) if columns else frame


def _manifest_path(root: Path) -> Path:
    return root / "_manifest.json"


def _load_manifest(root: Path) -> dict[str, Any]:
    path = _manifest_path(root)
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def sync(
    *,
    root: Path | None = None,
    now: pd.Timestamp | str | None = None,
    full: bool = False,
) -> dict[str, Any]:
    """同步所有日頻表；回傳 manifest。"""
    target = root or _root()
    target.mkdir(parents=True, exist_ok=True)
    current_month = pd.Timestamp(now or datetime.now()).to_period("M")
    previous = _load_manifest(target)
    previous_current = previous.get("current_month")
    rebuild_base = full or not previous or previous_current != str(current_month)
    summary: dict[str, Any] = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "current_month": str(current_month),
        "base_compression": COMPLETE_COMPRESSION,
        "current_compression": CURRENT_COMPRESSION,
        "datasets": {},
    }
    for name, date_column in DATASETS.items():
        frame = _read(name)
        if frame.empty:
            continue
        frame = frame.copy()
        months = _month(frame, date_column)
        frame = frame.loc[months.notna()].copy()
        months = months.loc[months.notna()]
        base = frame.loc[months < current_month]
        current = frame.loc[months == current_month]
        folder = target / name
        base_path = folder / "base.parquet"
        current_path = folder / "current.parquet"
        if rebuild_base or not base_path.is_file():
            _atomic_parquet(_sort(base, name), base_path, COMPLETE_COMPRESSION)
        if not current.empty:
            _atomic_parquet(_sort(current, name), current_path, CURRENT_COMPRESSION)
        elif current_path.exists():
            current_path.unlink()
        summary["datasets"][name] = {
            "rows": int(len(frame)),
            "base_rows": int(len(base)),
            "current_rows": int(len(current)),
            "min": str(pd.to_datetime(frame[date_column]).min().date()),
            "max": str(pd.to_datetime(frame[date_column]).max().date()),
        }
        print(
            f"{name}: {len(frame):,} rows；base {len(base):,}（zstd）、"
            f"current {len(current):,}（snappy）",
            flush=True,
        )
    _manifest_path(target).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Parquet base + current 儲存層")
    sub = parser.add_subparsers(dest="command", required=True)
    sync_parser = sub.add_parser("sync")
    sync_parser.add_argument("--full", action="store_true", help="重建 base.parquet")
    sub.add_parser("status")
    args = parser.parse_args()
    if args.command == "status":
        root = _root()
        manifest = _load_manifest(root)
        print(json.dumps({"root": str(root), **manifest}, ensure_ascii=False, indent=2))
        return
    result = sync(full=args.full)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
