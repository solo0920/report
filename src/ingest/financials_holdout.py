"""Independent 2025–2026 financial-statement ingest for descriptive display.

This module deliberately does **not** reuse the research financial cache or the
research date window.  It fetches 2025-01-01 onward into
``data/holdout/pilot/`` first; promotion to
``data/holdout/clean_full/financial_statements.parquet`` is explicit.

It never writes ``data/clean/`` and never changes ``config/main.yaml``.
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT, Config, load_config
from src.ingest.financials import build_financial_table, download_financials
from src.ingest.finmind import FinMindError, load_universe
from src.schemas import FINANCIAL_STATEMENTS, validate_table

HOLDOUT_START = "2025-01-01"
PILOT_DIR = PROJECT_ROOT / "data" / "holdout" / "pilot"
PROMOTE_PATH = PROJECT_ROOT / "data" / "holdout" / "clean_full" / "financial_statements.parquet"
NO_DATA_PATH = PROJECT_ROOT / "data" / "holdout" / "clean_full" / "financial_statements_no_data.json"


def _no_data_codes() -> set[str]:
    if not NO_DATA_PATH.is_file():
        return set()
    try:
        payload = json.loads(NO_DATA_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return set()
    codes = payload.get("codes") if isinstance(payload, dict) else payload
    return {str(code) for code in (codes or [])}


def _record_no_data(codes: list[str]) -> None:
    """Remember stocks with no 2025+ financial rows so batches can skip them."""
    if not codes:
        return
    existing = _no_data_codes()
    merged = sorted(existing | {str(code) for code in codes})
    NO_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    NO_DATA_PATH.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "codes": merged,
                "reason": "FinMind 回傳 0 筆 2025-01-01 以後財報（多為已下市或無資料）",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _assert_holdout_path(path: Path) -> None:
    root = (PROJECT_ROOT / "data" / "holdout").resolve()
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"holdout 財報只能寫入 {root}，拒絕 {path}")


def _select_universe(
    cfg: Config,
    codes: list[str] | None,
    limit: int,
    *,
    only_missing: bool = False,
) -> pd.DataFrame:
    universe = load_universe(cfg.resolve_path("data.universe_file"))
    if codes:
        wanted = {str(code).strip() for code in codes if str(code).strip()}
        selected = universe.loc[universe["stock_id"].astype(str).isin(wanted)].copy()
        missing = sorted(wanted - set(selected["stock_id"].astype(str)))
        if missing:
            raise ValueError(f"pilot 宇宙找不到股票：{', '.join(missing)}")
        return selected
    if only_missing and PROMOTE_PATH.is_file():
        existing = set(
            pd.read_parquet(PROMOTE_PATH, columns=["stock_id"])["stock_id"].astype(str)
        )
        universe = universe.loc[~universe["stock_id"].astype(str).isin(existing)].copy()
    if only_missing:
        no_data = _no_data_codes()
        if no_data:
            universe = universe.loc[~universe["stock_id"].astype(str).isin(no_data)].copy()
    return universe.head(max(1, limit)).copy()


def run_pilot(
    cfg: Config,
    *,
    codes: list[str] | None = None,
    limit: int = 3,
    start: str = HOLDOUT_START,
    end: str | None = None,
    output_dir: Path | None = None,
    promote: bool = False,
    only_missing: bool = False,
) -> dict[str, Any]:
    """Fetch a small holdout financial pilot and optionally promote it."""
    end_date = end or date.today().isoformat()
    if pd.Timestamp(start) < pd.Timestamp(HOLDOUT_START):
        raise ValueError(f"holdout 財報 start 不得早於 {HOLDOUT_START}")
    target = (output_dir or PILOT_DIR).expanduser().resolve()
    _assert_holdout_path(target)
    target.mkdir(parents=True, exist_ok=True)

    universe = _select_universe(cfg, codes, limit, only_missing=only_missing)
    collected = download_financials(
        cfg,
        universe,
        limit=None,
        progress_path=target / "progress.json",
        start=start,
        end=end_date,
    )
    attempted = {str(code) for code in collected}
    try:
        table = build_financial_table(collected)
    except FinMindError:
        table = pd.DataFrame()
    table = table.loc[
        (table["date"] >= pd.Timestamp(start)) & (table["date"] <= pd.Timestamp(end_date))
    ].reset_index(drop=True)
    loaded = {str(code) for code in table["stock_id"].unique()} if not table.empty else set()
    no_data = sorted(attempted - loaded)

    output = target / "financial_statements.parquet"
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "source": "FinMind TaiwanStockFinancialStatements/BalanceSheet/CashFlowsStatement",
        "license_note": "FinMind 使用條款；僅本機描述性使用，不對外散布原始資料",
        "holdout_start": HOLDOUT_START,
        "requested_start": start,
        "requested_end": end_date,
        "codes": sorted(loaded),
        "no_data_codes": no_data,
        "row_count": len(table),
        "date_min": str(table["date"].min().date()) if not table.empty else None,
        "date_max": str(table["date"].max().date()) if not table.empty else None,
        "columns": table.columns.tolist(),
        "path": str(output.relative_to(PROJECT_ROOT)),
        "promoted": False,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    progress_path = target / "progress.json"
    if progress_path.is_file():
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
        manifest["batch"] = {
            "total": progress.get("total"),
            "completed": progress.get("completed"),
            "rate_limited": bool(progress.get("rate_limited")),
            "failed": progress.get("failed") or {},
        }
    _record_no_data(no_data)
    if table.empty:
        manifest["note"] = "本批沒有 2025+ 財報；已記錄 no_data_codes，下次 --only-missing 會跳過。"
        (target / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return manifest

    validate_table(table, FINANCIAL_STATEMENTS)
    from src.data.io import atomic_to_parquet

    atomic_to_parquet(table, output)
    if promote:
        _promote_table(table, manifest)

    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def _promote_table(table: pd.DataFrame, manifest: dict[str, Any]) -> None:
    """Merge a validated holdout table into clean_full and write its manifest."""
    _assert_holdout_path(PROMOTE_PATH)
    PROMOTE_PATH.parent.mkdir(parents=True, exist_ok=True)
    if PROMOTE_PATH.is_file():
        existing = pd.read_parquet(PROMOTE_PATH)
        merged = pd.concat([existing, table], ignore_index=True)
    else:
        merged = table.copy()
    merged = merged.drop_duplicates(
        subset=["stock_id", "date", "statement", "type"], keep="last"
    ).reset_index(drop=True)
    merged.to_parquet(PROMOTE_PATH, index=False)
    manifest["promoted"] = True
    manifest["promote_path"] = str(PROMOTE_PATH.relative_to(PROJECT_ROOT))
    manifest["promote_row_count"] = len(merged)
    (PROMOTE_PATH.parent / "financial_statements_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def promote_existing(pilot_dir: Path) -> dict[str, Any]:
    """Promote an already-fetched pilot parquet without touching the API."""
    target = pilot_dir.expanduser().resolve()
    _assert_holdout_path(target)
    path = target / "financial_statements.parquet"
    if not path.is_file():
        raise FileNotFoundError(f"找不到 pilot 財報：{path}")
    table = pd.read_parquet(path)
    validate_table(table, FINANCIAL_STATEMENTS)
    if table.empty:
        raise ValueError("pilot 財報是空的")
    if (table["date"] < pd.Timestamp(HOLDOUT_START)).any():
        raise ValueError(f"pilot 財報含 {HOLDOUT_START} 以前的日期")
    manifest_path = target / "manifest.json"
    manifest: dict[str, Any] = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    )
    manifest.setdefault("schema_version", 1)
    manifest.setdefault("holdout_start", HOLDOUT_START)
    manifest.setdefault("codes", sorted(table["stock_id"].astype(str).unique().tolist()))
    manifest.setdefault("row_count", len(table))
    manifest.setdefault("date_min", str(table["date"].min().date()))
    manifest.setdefault("date_max", str(table["date"].max().date()))
    manifest.setdefault("path", str(path.relative_to(PROJECT_ROOT)))
    manifest["promoted_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    _promote_table(table, manifest)
    if manifest.get("no_data_codes"):
        _record_no_data([str(code) for code in manifest["no_data_codes"]])
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取 2025–2026 財報（獨立 holdout 路徑）")
    parser.add_argument("--codes", default="", help="逗號分隔股票代號；預設取 pilot 前 N 檔")
    parser.add_argument("--limit", type=int, default=3, help="未指定 codes 時抓取前 N 檔")
    parser.add_argument("--start", default=HOLDOUT_START)
    parser.add_argument("--end", default=None, help="預設今天")
    parser.add_argument("--output", default="", help="預設 data/holdout/pilot")
    parser.add_argument("--promote", action="store_true", help="合併到 data/holdout/clean_full")
    parser.add_argument("--only-missing", action="store_true", help="只抓 holdout 尚未有財報的股票")
    parser.add_argument("--promote-only", action="store_true", help="不抓 API，只把既有 pilot parquet 合併")
    args = parser.parse_args()
    codes = [item.strip() for item in args.codes.split(",") if item.strip()]
    output = Path(args.output).expanduser() if args.output else None
    if args.promote_only:
        manifest = promote_existing(output or PILOT_DIR)
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return
    manifest = run_pilot(
        load_config(),
        codes=codes or None,
        limit=args.limit,
        start=args.start,
        end=args.end,
        output_dir=output,
        promote=args.promote,
        only_missing=args.only_missing,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
