"""完整宇宙分批抓取（Stage 3）。

使用方式：
    uv run python -m src.ingest.full_universe --limit 20
    uv run python -m src.ingest.full_universe --limit 0   # 只重建已快取資料

輸出：`data/clean_full/`、`data/features_full/`（特徵由研究入口建立）與
`reports/full_v1_dev/data_quality.md`。原始 JSON 與 pilot 共用 `data/raw/finmind/` 快取。
"""

from __future__ import annotations

import argparse
import json
from datetime import date

import pandas as pd

from src.config import PROJECT_ROOT, Config, load_config
from src.ingest.finmind import (
    DATASETS,
    FinMindClient,
    build_benchmark_table,
    build_clean_tables,
    download_benchmark,
    download_universe,
    write_clean_tables,
    write_data_quality_report,
)
from src.obs.runlog import run as run_log


def load_full_candidates(cfg: Config) -> pd.DataFrame:
    """讀取完整宇宙候選清單，轉成 pilot ingest 相容的 group 欄位。"""
    path = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    if not path.is_file():
        raise FileNotFoundError(
            "缺少 config/full_universe_candidates.csv；"
            "先執行 uv run python -m src.universe.full"
        )
    frame = pd.read_csv(path, dtype={"stock_id": "string"})
    required = {"stock_id", "name", "industry", "market", "status"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"full_universe_candidates.csv 缺少欄位：{sorted(missing)}")
    frame["group"] = frame["status"].map({"current": "current", "delisted": "delisted"}).fillna("current")
    frame["market"] = frame["market"].fillna("unknown")
    frame["name"] = frame["name"].fillna(frame["stock_id"])
    frame["industry"] = frame["industry"].fillna("未知")
    return frame.loc[:, ["stock_id", "name", "industry", "market", "group"]].reset_index(drop=True)


def full_config(cfg: Config) -> Config:
    """完整宇宙的資料路徑；不覆寫 pilot 的 clean／features。"""
    return cfg.with_overrides(
        {
            "paths.clean_dir": "data/clean_full",
            "paths.feature_dir": "data/features_full",
        }
    )


def run_full_ingest(cfg: Config, *, limit: int | None = None) -> dict[str, pd.DataFrame]:
    """分批抓取並重建 full clean tables；limit 為本次新增股票數。"""
    full_cfg = full_config(cfg)
    universe = load_full_candidates(cfg)
    progress_path = full_cfg.resolve_path("data.raw_dir") / "full_progress.json"
    print(
        f"full universe: {len(universe):,} 檔；本次新增上限 "
        f"{'全部' if limit is None else limit}",
        flush=True,
    )
    collected = download_universe(
        full_cfg,
        universe,
        progress_path=progress_path,
        limit=limit,
    )
    tables = build_clean_tables(full_cfg, universe, collected)
    tables["benchmark_index"] = build_benchmark_table(full_cfg, download_benchmark(full_cfg))
    tables = write_clean_tables(full_cfg, tables)
    progress = (
        json.loads(progress_path.read_text(encoding="utf-8"))
        if progress_path.is_file()
        else {}
    )
    write_data_quality_report(
        full_cfg,
        tables,
        progress,
        version="full_v1_dev",
        scope="full",
        universe_total=len(universe),
    )
    return tables


def load_cached_data(cfg: Config, universe: pd.DataFrame) -> dict[str, dict[str, list[dict]]]:
    """重建用：讀取每檔最新可用的原始快取，不呼叫 API。"""
    raw_dir = cfg.resolve_path("data.raw_dir")
    collected: dict[str, dict[str, list[dict]]] = {}
    for stock_id in sorted(universe["stock_id"].astype(str).unique()):
        stock_data: dict[str, list[dict]] = {}
        for dataset in DATASETS:
            files = sorted((raw_dir / dataset).glob(f"{stock_id}_*.json"))
            if not files:
                continue
            try:
                stock_data[dataset] = json.loads(files[-1].read_text(encoding="utf-8")).get("data", [])
            except (OSError, json.JSONDecodeError):
                continue
        if stock_data:
            collected[stock_id] = stock_data
    return collected


def run_full_rebuild(cfg: Config) -> dict[str, pd.DataFrame]:
    """用所有現有快取重建，不新增抓取。"""
    full_cfg = full_config(cfg)
    universe = load_full_candidates(cfg)
    collected = load_cached_data(full_cfg, universe)
    print(f"rebuild from cache: {len(collected):,} stocks", flush=True)
    tables = build_clean_tables(full_cfg, universe, collected)
    tables["benchmark_index"] = build_benchmark_table(full_cfg, download_benchmark(full_cfg))
    tables = write_clean_tables(full_cfg, tables)
    completed = int(tables["security_master"]["stock_id"].nunique())
    write_data_quality_report(
        full_cfg,
        tables,
        {"completed": completed, "total": len(universe), "failed": {}, "skipped": []},
        version="full_v1_dev",
        scope="full",
        universe_total=len(universe),
    )
    return tables


def run_full_fetch(cfg: Config, *, limit: int) -> None:
    """只抓取並更新快取，不重建 clean tables；供每小時分批排程使用。"""
    full_cfg = full_config(cfg)
    universe = load_full_candidates(cfg)
    progress_path = full_cfg.resolve_path("data.raw_dir") / "full_progress.json"
    print(
        f"full universe fetch-only：{len(universe):,} 檔；本次新增上限 {limit}",
        flush=True,
    )
    download_universe(
        full_cfg,
        universe,
        progress_path=progress_path,
        limit=limit,
        new_only=True,
    )
    client = FinMindClient(full_cfg)
    complete = sum(
        client.has_complete_cache(str(stock_id))
        for stock_id in universe["stock_id"]
    )
    print(
        f"fetch-only 完成；累計完整快取 {complete:,} / {len(universe):,}",
        flush=True,
    )


def main() -> None:
    """CLI 入口。"""
    parser = argparse.ArgumentParser(description="完整宇宙分批抓取")
    parser.add_argument("--limit", type=int, default=20, help="本次新增股票數；0 只重建快取")
    parser.add_argument(
        "--fetch-only",
        action="store_true",
        help="只抓取並更新快取，不重建 clean tables",
    )
    parser.add_argument(
        "--end-date",
        default=None,
        help="覆寫 data.end_date（YYYY-MM-DD）；用於包含維護後的最新快取",
    )
    parser.add_argument(
        "--rebuild-cache",
        action="store_true",
        help="用所有現有快取重建，不呼叫 API",
    )
    args = parser.parse_args()
    cfg = load_config()
    if args.end_date:
        try:
            date.fromisoformat(args.end_date)
        except ValueError as exc:
            raise SystemExit(f"end-date 格式錯誤：{args.end_date}") from exc
        cfg = cfg.with_overrides({"data.end_date": args.end_date})
    pipeline = (
        "rebuild"
        if args.rebuild_cache
        else "fetch_full"
        if args.fetch_only
        else "full_ingest"
    )
    with run_log(
        pipeline,
        trigger="manual",
        metadata={"limit": args.limit, "end_date": args.end_date},
    ) as logger:
        if args.rebuild_cache:
            with logger.step("rebuild_from_cache", "clean"):
                tables = run_full_rebuild(cfg)
            print(
                f"重建完成：{tables['security_master']['stock_id'].nunique():,} 檔、"
                f"{len(tables['daily_prices']):,} 筆日行情",
                flush=True,
            )
            logger.finish(
                counts={
                    "stocks": int(
                        tables["security_master"]["stock_id"].nunique()
                    ),
                    "rows": int(len(tables["daily_prices"])),
                }
            )
            return
        if args.fetch_only:
            with logger.step("fetch_only", "fetch"):
                run_full_fetch(cfg, limit=max(0, args.limit))
            logger.finish(counts={"limit": max(0, args.limit)})
            return
        with logger.step("full_ingest", "fetch"):
            tables = run_full_ingest(cfg, limit=max(0, args.limit))
        print(
            f"完成：{tables['security_master']['stock_id'].nunique():,} 檔、"
            f"{len(tables['daily_prices']):,} 筆日行情",
            flush=True,
        )
        logger.finish(
            counts={
                "stocks": int(tables["security_master"]["stock_id"].nunique()),
                "rows": int(len(tables["daily_prices"])),
            }
        )


if __name__ == "__main__":
    main()
