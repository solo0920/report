"""完整宇宙日常維護：抓取一批待更新標的，增量合併 clean tables。

流程：
1. 讀取 `.run/history_check.json` 的官方最新日期（沒有就退回今天）。
2. 依本地 clean tables 找出待更新（stale）與缺資料（missing）標的。
3. 只抓取這一小批（預設 55 檔），避免重讀、重寫整個宇宙。
4. 將新資料覆蓋同一批 stock_id 的舊列，寫回 `data/clean_full`。
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
from contextlib import AbstractContextManager, nullcontext
from datetime import date
from typing import Any, TextIO

import pandas as pd

from src.config import PROJECT_ROOT, Config, load_config
from src.data.priority_groups import priority_stock_rank
from src.ingest.finmind import (
    build_benchmark_table,
    build_clean_tables,
    download_benchmark,
    download_universe,
    stratified_order,
    write_clean_tables,
    write_data_quality_report,
)
from src.ingest.full_universe import (
    full_config,
    load_full_candidates,
)
from src.obs.runlog import RunLogger, run

CHECK_PATH = PROJECT_ROOT / ".run" / "history_check.json"
LOCK_PATH = PROJECT_ROOT / ".run" / "history_maintenance.lock"
TABLES = (
    "daily_prices",
    "monthly_revenue",
    "institutional_flows",
    "daily_valuation",
    "security_master",
    "benchmark_index",
)
KEYS = {
    "daily_prices": ["stock_id", "date"],
    "monthly_revenue": ["stock_id", "revenue_month"],
    "institutional_flows": ["stock_id", "date"],
    "daily_valuation": ["stock_id", "date"],
    "security_master": ["stock_id"],
    "benchmark_index": ["date"],
}


def _stock_count() -> int:
    """目前 clean_full 的股票數；用來記錄本批新增檔數。"""
    path = full_config(load_config()).resolve_path("paths.clean_dir") / "security_master.parquet"
    if not path.is_file():
        return 0
    return int(pd.read_parquet(path, columns=["stock_id"])["stock_id"].nunique())


def _step(
    logger: RunLogger | None, name: str, stage: str
) -> AbstractContextManager[Any]:
    """有 logger 時建立 step，否則 no-op。"""
    return logger.step(name, stage) if logger is not None else nullcontext()


def _acquire_lock() -> TextIO | None:
    """避免 UI 更新與背景排程同時寫入快取。"""
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    handle = LOCK_PATH.open("w", encoding="utf-8")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        print("history maintenance 已在執行中；本次跳過", flush=True)
        return None
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def latest_checked_date() -> str:
    """回傳官方檢查的最新日期；沒有檢查紀錄時使用今天。"""
    if CHECK_PATH.is_file():
        try:
            payload = json.loads(CHECK_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        values = [
            payload.get("twse_price_date"),
            payload.get("tpex_price_date"),
        ]
        dates = [str(value) for value in values if value]
        if dates:
            return max(dates)
    return date.today().isoformat()


def _checked_payload() -> dict[str, Any]:
    if not CHECK_PATH.is_file():
        return {}
    try:
        payload = json.loads(CHECK_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _expected_price(payload: dict[str, Any], market: str) -> str | None:
    twse = payload.get("twse_price_date")
    tpex = payload.get("tpex_price_date")
    if market == "twse":
        return twse or tpex
    if market == "tpex":
        return tpex or twse
    values = [value for value in (twse, tpex) if value]
    return max(values) if values else None


def _latest_with_holdout(cfg: Config, table: str, column: str) -> dict[str, Any]:
    """抓取排程用的最新日期；可讀 holdout 目錄，僅作 stale 判斷。

    研究 loader 仍被 `src.data.holdout` 擋在 2024 以前；這裡只是 ingest
    內部判斷「這檔股票的最新資料到哪」，避免 clean 切出 holdout 後
    所有股票都被誤判為 stale。
    """
    from src.data.holdout import holdout_dir

    clean = full_config(cfg).resolve_path("paths.clean_dir")
    frames = []
    for path in (
        clean / f"{table}.parquet",
        holdout_dir() / clean.name / f"{table}.parquet",
    ):
        if not path.is_file():
            continue
        frame = pd.read_parquet(path, columns=["stock_id", column])
        if not frame.empty:
            frames.append(frame)
    if not frames:
        return {}
    merged = pd.concat(frames, ignore_index=True)
    values = merged.groupby("stock_id")[column].max()
    return {str(key): value for key, value in values.items()}


def _as_date(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    try:
        return pd.Timestamp(value).date().isoformat()
    except (TypeError, ValueError):
        return None


def _as_month(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    try:
        return pd.Timestamp(value).strftime("%Y-%m")
    except (TypeError, ValueError):
        return None


def select_batch(
    cfg: Config,
    *,
    limit: int,
    codes: list[str] | None = None,
) -> pd.DataFrame:
    """選出 stale 優先、missing 次之的更新批次。"""
    candidates = load_full_candidates(cfg)
    if codes:
        wanted = {code.strip() for code in codes if code.strip()}
        return candidates.loc[candidates["stock_id"].astype(str).isin(wanted)].copy()
    if limit <= 0:
        return candidates.iloc[0:0].copy()

    last_price = _latest_with_holdout(cfg, "daily_prices", "date")
    last_revenue = _latest_with_holdout(cfg, "monthly_revenue", "revenue_month")
    last_inst = _latest_with_holdout(cfg, "institutional_flows", "date")
    last_valuation = _latest_with_holdout(cfg, "daily_valuation", "date")
    checked = _checked_payload()
    expected_revenue = checked.get("twse_revenue_month")

    stale: list[str] = []
    missing: list[str] = []
    for row in candidates.itertuples(index=False):
        stock_id = str(row.stock_id)
        market = str(row.market or "").strip().lower()
        group = str(row.group or "current").strip().lower()
        price = _as_date(last_price.get(stock_id))
        revenue = _as_month(last_revenue.get(stock_id))
        inst = _as_date(last_inst.get(stock_id))
        valuation = _as_date(last_valuation.get(stock_id))
        if group == "delisted":
            if not price:
                missing.append(stock_id)
            continue
        if not price or not revenue:
            missing.append(stock_id)
            continue
        expected = _expected_price(checked, market)
        if not expected or not expected_revenue:
            continue
        if (
            price < expected
            or not inst
            or inst < expected
            or not valuation
            or valuation < expected
            or revenue < expected_revenue
        ):
            stale.append(stock_id)
    selected = stale + missing
    frame = candidates.loc[candidates["stock_id"].astype(str).isin(selected)].copy()
    if frame.empty:
        return frame
    priority = priority_stock_rank()
    frame["stock_id"] = frame["stock_id"].astype(str)
    frame["_priority_rank"] = frame["stock_id"].map(priority).fillna(len(priority) + 1)
    frame["_status_rank"] = frame["stock_id"].map(
        {stock_id: 0 for stock_id in stale} | {stock_id: 1 for stock_id in missing}
    ).fillna(2)
    priority_frame = frame.loc[frame["_priority_rank"] <= len(priority)].sort_values(
        ["_priority_rank", "_status_rank", "stock_id"]
    )
    rest = frame.loc[frame["_priority_rank"] > len(priority)].drop(
        columns=["_priority_rank", "_status_rank"]
    )
    rest = stratified_order(
        rest,
        candidates,
        set(last_price),
        seed=int(cfg.get("data.fetch_seed", 20261209)),
    )
    ordered = pd.concat(
        [
            priority_frame.drop(columns=["_priority_rank", "_status_rank"]),
            rest,
        ],
        ignore_index=True,
    )
    if limit > 0:
        ordered = ordered.head(limit)
    return ordered


def _merge_table(
    existing: pd.DataFrame,
    fresh: pd.DataFrame,
    keys: list[str],
    selected_ids: set[str],
) -> pd.DataFrame:
    """移除同批 stock_id 的舊列，併入新資料。"""
    if "stock_id" in existing.columns:
        existing = existing.loc[~existing["stock_id"].astype(str).isin(selected_ids)]
    if fresh.empty:
        return existing.reset_index(drop=True)
    merged = pd.concat([existing, fresh], ignore_index=True)
    present_keys = [key for key in keys if key in merged.columns]
    if present_keys:
        merged = merged.drop_duplicates(subset=present_keys, keep="last")
    return merged.sort_values(present_keys).reset_index(drop=True) if present_keys else merged


def run_incremental(
    cfg: Config,
    *,
    limit: int,
    codes: list[str] | None = None,
    logger: RunLogger | None = None,
) -> int:
    """抓取並增量合併；回傳本次處理檔數。"""
    with _step(logger, "select_batch", "fetch"):
        batch = select_batch(cfg, limit=limit, codes=codes)
    if batch.empty:
        print("沒有需要更新的標的", flush=True)
        return 0
    full_cfg = full_config(cfg)
    progress_path = full_cfg.resolve_path("data.raw_dir") / "full_progress.json"
    print(
        f"批次：{len(batch)} 檔（台灣50群組 → Barra-style 投組 → 其他；優先 stale，其次 missing）",
        flush=True,
    )
    with _step(logger, "download_universe", "fetch"):
        collected = download_universe(
            full_cfg,
            batch,
            progress_path=progress_path,
            limit=len(batch),
            preserve_order=True,
        )
    with _step(logger, "build_clean_tables", "clean"):
        fresh = build_clean_tables(full_cfg, batch, collected)
    progress = (
        json.loads(progress_path.read_text(encoding="utf-8"))
        if progress_path.is_file()
        else {}
    )
    processed_ids = {str(item) for item in collected}

    clean = full_cfg.resolve_path("paths.clean_dir")
    tables: dict[str, pd.DataFrame] = {}
    with _step(logger, "merge_tables", "clean"):
        for name in TABLES:
            path = clean / f"{name}.parquet"
            existing = pd.read_parquet(path) if path.is_file() else pd.DataFrame()
            if name == "benchmark_index":
                tables[name] = existing
                continue
            tables[name] = _merge_table(
                existing, fresh.get(name, pd.DataFrame()), KEYS[name], processed_ids
            )
        try:
            tables["benchmark_index"] = build_benchmark_table(
                full_cfg, download_benchmark(full_cfg)
            )
        except Exception as exc:  # noqa: BLE001 - 基準更新失敗不阻斷個股批次
            print(f"基準指數更新失敗，保留舊資料：{exc}", flush=True)
    with _step(logger, "write_tables", "clean"):
        tables = write_clean_tables(full_cfg, tables)
        write_data_quality_report(
            full_cfg,
            tables,
            progress,
            version="full_v1_dev",
            scope="full",
            universe_total=len(load_full_candidates(cfg)),
        )
    print(
        f"增量更新完成：{len(processed_ids):,} 檔、"
        f"{len(tables['daily_prices']):,} 筆日行情",
        flush=True,
    )
    return len(processed_ids)


def main() -> None:
    """CLI：抓取一批並增量更新 clean tables。"""
    parser = argparse.ArgumentParser(description="完整宇宙日常維護")
    parser.add_argument("--limit", type=int, default=55, help="本次新增股票數")
    parser.add_argument("--codes", default=None, help="以逗號分隔的指定股票代號")
    parser.add_argument(
        "--end-date",
        default=None,
        help="覆寫抓取截止日（YYYY-MM-DD）；預設採官方檢查日期",
    )
    parser.add_argument(
        "--fetch-only",
        action="store_true",
        help="只抓取並更新快取，不做增量合併",
    )
    args = parser.parse_args()

    lock = _acquire_lock()
    if lock is None:
        return
    try:
        end_date = args.end_date or latest_checked_date()
        try:
            date.fromisoformat(end_date)
        except ValueError as exc:
            raise SystemExit(f"end-date 格式錯誤：{end_date}") from exc
        cfg = load_config().with_overrides({"data.end_date": end_date})
        codes = [item.strip() for item in (args.codes or "").split(",") if item.strip()]
        print(
            f"history maintenance：end_date={end_date}、limit={max(0, args.limit)}、"
            f"codes={len(codes) if codes else 'auto'}",
            flush=True,
        )
        with run(
            "fetch_full",
            trigger="schedule",
            metadata={
                "end_date": end_date,
                "limit": max(0, args.limit),
                "codes": codes,
            },
        ) as logger:
            if args.fetch_only:
                with logger.step("select_batch", "fetch"):
                    batch = select_batch(
                        cfg, limit=max(0, args.limit), codes=codes or None
                    )
                if batch.empty:
                    print("沒有需要更新的標的", flush=True)
                    logger.finish(counts={"stocks_processed": 0})
                    return
                progress_path = (
                    full_config(cfg).resolve_path("data.raw_dir") / "full_progress.json"
                )
                with logger.step("download_universe", "fetch"):
                    download_universe(
                        full_config(cfg),
                        batch,
                        progress_path=progress_path,
                        limit=len(batch),
                        preserve_order=True,
                    )
                logger.finish(counts={"stocks_processed": len(batch)})
                return
            before = _stock_count()
            processed = run_incremental(
                cfg,
                limit=max(0, args.limit),
                codes=codes or None,
                logger=logger,
            )
            after = _stock_count()
            logger.finish(
                counts={
                    "stocks_processed": processed,
                    "stocks_added": max(0, after - before),
                    "stocks_total": after,
                }
            )
    finally:
        lock.close()


if __name__ == "__main__":
    main()
