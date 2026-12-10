"""把官方 OpenAPI 最新快照併入 clean／holdout。

安全原則：

- 只新增最新日期／最新月份，不改寫歷史。
- 同一 key 已有 FinMind 值時保留本地值；差異寫入 conflict，不靜默覆蓋。
- 日行情用 anchored return 併入；沒有前一日還原價基底時跳過，不假裝有還原價。
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT, Config, load_config
from src.data.holdout import holdout_dir, split_frame, write_holdout_tables
from src.ingest.full_universe import full_config, load_full_candidates

TABLE_KEYS = {
    "daily_prices": ["stock_id", "date"],
    "daily_valuation": ["stock_id", "date"],
    "monthly_revenue": ["stock_id", "revenue_month"],
}
DATE_COLUMNS = {
    "daily_prices": "date",
    "daily_valuation": "date",
    "monthly_revenue": "revenue_month",
}
PRICE_COLUMNS = [
    "stock_id",
    "date",
    "open_adj",
    "high_adj",
    "low_adj",
    "close_adj",
    "volume_shares",
    "turnover_twd",
    "open_limit_up",
    "open_limit_down",
]
VALUATION_COLUMNS = ["stock_id", "date", "pbr", "per", "dividend_yield"]
REVENUE_COLUMNS = ["stock_id", "revenue_month", "revenue", "announce_date"]


@dataclass
class MergeReport:
    """單一資料表的合併結果；conflicts 只保留前 50 筆避免報告爆炸。"""

    table: str
    official_rows: int = 0
    new_rows: int = 0
    matched_rows: int = 0
    conflict_count: int = 0
    conflicts: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    skipped_counts: dict[str, int] = field(default_factory=dict)

    def skip(self, reason: str, detail: str = "") -> None:
        self.skipped_counts[reason] = self.skipped_counts.get(reason, 0) + 1
        if len(self.skipped) < 50:
            self.skipped.append(f"{detail}: {reason}" if detail else reason)

    def conflict(self, message: str) -> None:
        self.conflict_count += 1
        if len(self.conflicts) < 50:
            self.conflicts.append(message)

    def as_dict(self) -> dict[str, Any]:
        return {
            "table": self.table,
            "official_rows": self.official_rows,
            "new_rows": self.new_rows,
            "matched_rows": self.matched_rows,
            "conflict_count": self.conflict_count,
            "conflicts": self.conflicts,
            "skipped_count": sum(self.skipped_counts.values()),
            "skipped_reasons": self.skipped_counts,
            "skipped": self.skipped,
        }


def _resolve_root(cfg: Config) -> Path:
    configured = str(cfg.get("data.official_dir", "data/official"))
    path = Path(configured).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def latest_snapshot(root: Path | None = None, cfg: Config | None = None) -> Path:
    """回傳最新 official staging 目錄；沒有快照時報錯。"""
    base = root or _resolve_root(cfg or load_config())
    directories = sorted(path for path in base.glob("*") if path.is_dir())
    if not directories:
        raise FileNotFoundError(f"找不到官方快照：{base}")
    return directories[-1]


SNAPSHOT_FILES = {
    "daily_prices": "prices.parquet",
    "daily_valuation": "valuation.parquet",
    "monthly_revenue": "monthly_revenue.parquet",
}


def load_snapshot(path: Path) -> dict[str, pd.DataFrame]:
    """讀取 staging；缺少的檔案以空表表示。"""
    frames: dict[str, pd.DataFrame] = {}
    for name, filename in SNAPSHOT_FILES.items():
        file = path / filename
        frames[name] = pd.read_parquet(file) if file.is_file() else pd.DataFrame()
    manifest_path = path / "manifest.json"
    frames["manifest"] = (
        pd.DataFrame([json.loads(manifest_path.read_text(encoding="utf-8"))])
        if manifest_path.is_file()
        else pd.DataFrame()
    )
    return frames


def _read_local(cfg: Config, table: str) -> pd.DataFrame:
    """讀取 clean + holdout 的合併表；holdout 同 key 優先。"""
    clean_dir = full_config(cfg).resolve_path("paths.clean_dir")
    paths = [
        clean_dir / f"{table}.parquet",
        holdout_dir() / clean_dir.name / f"{table}.parquet",
    ]
    frames = [pd.read_parquet(path) for path in paths if path.is_file()]
    if not frames:
        return pd.DataFrame(columns=TABLE_KEYS[table])
    combined = pd.concat(frames, ignore_index=True)
    for column in TABLE_KEYS[table]:
        if column not in combined.columns:
            continue
        if column == "stock_id":
            combined[column] = combined[column].astype(str)
        else:
            combined[column] = pd.to_datetime(combined[column])
    return (
        combined.drop_duplicates(TABLE_KEYS[table], keep="last")
        .sort_values(TABLE_KEYS[table])
        .reset_index(drop=True)
    )


def _write_local(cfg: Config, table: str, combined: pd.DataFrame, new_rows: pd.DataFrame) -> None:
    """研究期間寫回 clean；新增的 holdout 列增量併入 holdout。"""
    clean_dir = full_config(cfg).resolve_path("paths.clean_dir")
    clean_dir.mkdir(parents=True, exist_ok=True)
    research, _ = split_frame(combined)
    research.to_parquet(clean_dir / f"{table}.parquet", index=False)
    if new_rows.empty:
        return
    _, holdout_new = split_frame(new_rows)
    if not holdout_new.empty:
        write_holdout_tables(holdout_dir() / clean_dir.name, {table: holdout_new})


def _combine(local: pd.DataFrame, new_rows: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    if new_rows.empty:
        return local.reset_index(drop=True)
    combined = pd.concat([local, new_rows], ignore_index=True)
    return combined.drop_duplicates(keys, keep="last").sort_values(keys).reset_index(drop=True)


def _value_conflict(left: Any, right: Any, tolerance: float) -> bool:
    if left is None or right is None or pd.isna(left) or pd.isna(right):
        return False
    return abs(float(left) - float(right)) > tolerance


def merge_valuation_frames(
    official: pd.DataFrame,
    local: pd.DataFrame,
    *,
    tolerance: float = 0.02,
) -> tuple[pd.DataFrame, pd.DataFrame, MergeReport]:
    """PER／PBR／殖利率：只補新 key；同 key 差異保留本地值。"""
    report = MergeReport("daily_valuation")
    if official.empty:
        return local, official, report
    official = official.loc[:, [column for column in VALUATION_COLUMNS if column in official.columns]].copy()
    official["date"] = pd.to_datetime(official["date"])
    report.official_rows = len(official)
    local_index = local.set_index(TABLE_KEYS["daily_valuation"]) if not local.empty else pd.DataFrame()
    new_rows: list[dict[str, Any]] = []
    for row in official.to_dict("records"):
        key = (str(row["stock_id"]), pd.Timestamp(row["date"]))
        if key in local_index.index:
            report.matched_rows += 1
            existing = local_index.loc[key]
            if isinstance(existing, pd.DataFrame):
                existing = existing.iloc[-1]
            for column in ("pbr", "per", "dividend_yield"):
                if _value_conflict(row.get(column), existing.get(column), tolerance):
                    report.conflict(
                        f"{key[0]} {key[1].date()} {column}: official={row.get(column)} local={existing.get(column)}"
                    )
            continue
        new_rows.append(row)
    fresh = pd.DataFrame(new_rows, columns=VALUATION_COLUMNS)
    report.new_rows = len(fresh)
    return _combine(local, fresh, TABLE_KEYS["daily_valuation"]), fresh, report


def merge_revenue_frames(
    official: pd.DataFrame,
    local: pd.DataFrame,
    *,
    relative_tolerance: float = 0.005,
) -> tuple[pd.DataFrame, pd.DataFrame, MergeReport]:
    """月營收：只補新月份；同月份差異保留本地值。"""
    report = MergeReport("monthly_revenue")
    if official.empty:
        return local, official, report
    official = official.loc[:, [column for column in REVENUE_COLUMNS if column in official.columns]].copy()
    official["revenue_month"] = pd.to_datetime(official["revenue_month"])
    report.official_rows = len(official)
    local_index = local.set_index(TABLE_KEYS["monthly_revenue"]) if not local.empty else pd.DataFrame()
    new_rows: list[dict[str, Any]] = []
    for row in official.to_dict("records"):
        key = (str(row["stock_id"]), pd.Timestamp(row["revenue_month"]))
        if key in local_index.index:
            report.matched_rows += 1
            existing = local_index.loc[key]
            if isinstance(existing, pd.DataFrame):
                existing = existing.iloc[-1]
            left = row.get("revenue")
            right = existing.get("revenue")
            if left is not None and right is not None and not pd.isna(left) and not pd.isna(right):
                scale = max(abs(float(right)), 1.0)
                if abs(float(left) - float(right)) / scale > relative_tolerance:
                    report.conflict(
                        f"{key[0]} {key[1].strftime('%Y-%m')}: official={left} local={right}"
                    )
            continue
        new_rows.append(row)
    fresh = pd.DataFrame(new_rows, columns=REVENUE_COLUMNS)
    fresh["announce_date"] = pd.to_datetime(fresh["announce_date"], errors="coerce")
    report.new_rows = len(fresh)
    combined = _combine(local, fresh, TABLE_KEYS["monthly_revenue"])
    combined["announce_date"] = pd.to_datetime(combined["announce_date"], errors="coerce")
    return combined, fresh, report


def _price_parity(
    local_rows: pd.DataFrame,
    official_row: dict[str, Any],
    *,
    return_tolerance: float,
) -> str | None:
    """同日期比對調整後報酬與官方參考價報酬；不一致回傳訊息。"""
    date = pd.Timestamp(official_row["date"])
    current = local_rows.loc[local_rows["date"] == date]
    previous = local_rows.loc[local_rows["date"] < date].tail(1)
    if current.empty or previous.empty:
        return None
    previous_close = float(previous.iloc[-1]["close_adj"])
    current_close = float(current.iloc[-1]["close_adj"])
    reference = official_row.get("prev_close_raw")
    raw_close = official_row.get("close_raw")
    if (
        not pd.notna(reference)
        or not pd.notna(raw_close)
        or reference is None
        or raw_close is None
        or float(reference) <= 0
        or previous_close <= 0
    ):
        return None
    local_return = current_close / previous_close - 1.0
    official_return = float(raw_close) / float(reference) - 1.0
    if abs(local_return - official_return) > return_tolerance:
        return (
            f"{official_row['stock_id']} {date.date()}: "
            f"official_return={official_return:.4f} local_return={local_return:.4f}"
        )
    return None


def merge_price_frames(
    official: pd.DataFrame,
    local: pd.DataFrame,
    *,
    previous_trading_date: pd.Timestamp | None,
    return_tolerance: float = 0.005,
    max_factor: float = 10.0,
) -> tuple[pd.DataFrame, pd.DataFrame, MergeReport]:
    """日行情 anchored return 合併。

    只有本地最後一日等於官方快照的前一交易日時才併入，避免跨缺口
    用錯基底。公司行動日仍用官方參考價（`prev_close_raw`）計算因子。
    """
    report = MergeReport("daily_prices")
    if official.empty:
        return local, official, report
    required = {"stock_id", "date", "open_raw", "high_raw", "low_raw", "close_raw", "prev_close_raw"}
    missing = required.difference(official.columns)
    if missing:
        raise ValueError(f"官方價格缺少欄位：{sorted(missing)}")
    official = official.copy()
    official["date"] = pd.to_datetime(official["date"])
    report.official_rows = len(official)
    local = local.copy()
    if not local.empty:
        local["date"] = pd.to_datetime(local["date"])
    grouped = (
        {str(key): frame.sort_values("date") for key, frame in local.groupby("stock_id")}
        if not local.empty
        else {}
    )
    new_rows: list[dict[str, Any]] = []
    for row in official.to_dict("records"):
        stock_id = str(row["stock_id"])
        date = pd.Timestamp(row["date"])
        rows = grouped.get(stock_id, pd.DataFrame())
        if not rows.empty and (rows["date"] == date).any():
            report.matched_rows += 1
            message = _price_parity(rows, row, return_tolerance=return_tolerance)
            if message:
                report.conflict(message)
            continue
        if rows.empty:
            report.skip("no_adjustment_base", stock_id)
            continue
        latest = rows.iloc[-1]
        latest_date = pd.Timestamp(latest["date"])
        if latest_date > date:
            report.skip("local_ahead", stock_id)
            continue
        if previous_trading_date is None or latest_date != pd.Timestamp(previous_trading_date):
            report.skip("gap_before_snapshot", stock_id)
            continue
        reference = row.get("prev_close_raw")
        latest_close = latest.get("close_adj")
        if (
            reference is None
            or latest_close is None
            or pd.isna(reference)
            or pd.isna(latest_close)
            or float(reference) <= 0
            or float(latest_close) <= 0
        ):
            report.skip("missing_reference", stock_id)
            continue
        factor = float(latest_close) / float(reference)
        if not pd.notna(factor) or factor <= 0 or factor > max_factor:
            report.skip("invalid_factor", stock_id)
            continue

        open_raw = _number_or_none(row.get("open_raw"))
        previous = float(reference)
        new_rows.append(
            {
                "stock_id": stock_id,
                "date": date,
                "open_adj": _scale(row.get("open_raw"), factor),
                "high_adj": _scale(row.get("high_raw"), factor),
                "low_adj": _scale(row.get("low_raw"), factor),
                "close_adj": _scale(row.get("close_raw"), factor),
                "volume_shares": float(_number_or_none(row.get("volume_shares")) or 0.0),
                "turnover_twd": float(_number_or_none(row.get("turnover_twd")) or 0.0),
                "open_limit_up": bool(open_raw is not None and open_raw >= previous * 1.095 - 1e-9),
                "open_limit_down": bool(open_raw is not None and open_raw <= previous * 0.905 + 1e-9),
            }
        )
    fresh = pd.DataFrame(new_rows, columns=PRICE_COLUMNS)
    report.new_rows = len(fresh)
    return _combine(local, fresh, TABLE_KEYS["daily_prices"]), fresh, report


def _number_or_none(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _scale(value: Any, factor: float) -> float | None:
    number = _number_or_none(value)
    return None if number is None else number * factor


def _filter_candidates(frame: pd.DataFrame, candidates: set[str]) -> pd.DataFrame:
    if frame.empty or "stock_id" not in frame.columns:
        return frame
    return frame.loc[frame["stock_id"].astype(str).isin(candidates)].reset_index(drop=True)


def run_merge(
    cfg: Config,
    snapshot: Path | None = None,
    *,
    include_prices: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """讀取快照、合併三張表並寫出報告；回傳摘要。"""
    path = snapshot or latest_snapshot(cfg=cfg)
    frames = load_snapshot(path)
    candidates = set(load_full_candidates(cfg)["stock_id"].astype(str))
    reports: dict[str, Any] = {}
    snapshot_date = None
    if not frames["daily_prices"].empty:
        snapshot_date = pd.to_datetime(frames["daily_prices"]["date"]).max()
    elif not frames["daily_valuation"].empty:
        snapshot_date = pd.to_datetime(frames["daily_valuation"]["date"]).max()

    local_prices = _read_local(cfg, "daily_prices")
    previous_trading_date = None
    if snapshot_date is not None and not local_prices.empty:
        earlier = local_prices.loc[pd.to_datetime(local_prices["date"]) < snapshot_date, "date"]
        if not earlier.empty:
            previous_trading_date = pd.to_datetime(earlier).max()

    tables = {
        "daily_valuation": lambda: merge_valuation_frames(
            _filter_candidates(frames["daily_valuation"], candidates),
            _read_local(cfg, "daily_valuation"),
        ),
        "monthly_revenue": lambda: merge_revenue_frames(
            _filter_candidates(frames["monthly_revenue"], candidates),
            _read_local(cfg, "monthly_revenue"),
        ),
    }
    if include_prices:
        tables["daily_prices"] = lambda: merge_price_frames(
            _filter_candidates(frames["daily_prices"], candidates),
            local_prices,
            previous_trading_date=previous_trading_date,
        )

    for table, merge in tables.items():
        combined, fresh, report = merge()
        reports[table] = report.as_dict()
        if not dry_run and report.new_rows:
            _write_local(cfg, table, combined, fresh)
            print(f"  merged {table}: +{report.new_rows:,} rows", flush=True)

    payload = {
        "snapshot": str(path),
        "snapshot_date": str(snapshot_date.date()) if snapshot_date is not None else None,
        "previous_trading_date": (
            str(pd.Timestamp(previous_trading_date).date()) if previous_trading_date is not None else None
        ),
        "dry_run": dry_run,
        "tables": reports,
    }
    if not dry_run:
        (path / "merge_report.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="合併官方 OpenAPI 快照到 clean／holdout")
    parser.add_argument("--snapshot", default=None, help="快照目錄；預設最新")
    parser.add_argument("--skip-prices", action="store_true", help="只併估值與月營收")
    parser.add_argument("--dry-run", action="store_true", help="只比對與統計，不寫檔")
    args = parser.parse_args()
    cfg = load_config()
    snapshot = Path(args.snapshot).expanduser() if args.snapshot else None
    payload = run_merge(
        cfg,
        snapshot,
        include_prices=not args.skip_prices,
        dry_run=args.dry_run,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
