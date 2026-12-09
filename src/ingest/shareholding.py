"""抓取逐日發行股數，供總市值與 Size 因子使用。

資料集：TaiwanStockShareholding
- NumberOfSharesIssued = 總發行股數，不是自由流通股數。
- 只用來計算總市值；公司行動仍以官方參考價事件表為準。
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime

import pandas as pd

from src.config import PROJECT_ROOT, load_config
from src.ingest.finmind import FinMindClient, FinMindError, RateLimitError
from src.obs.runlog import run as run_log

OUTPUT = PROJECT_ROOT / "data" / "clean" / "shareholding.parquet"
COVERAGE_PATH = PROJECT_ROOT / "data" / "clean" / "shareholding_coverage.json"


def load_coverage() -> dict[str, dict[str, object]]:
    """讀取逐檔股數 coverage。"""
    if not COVERAGE_PATH.is_file():
        return {}
    try:
        payload = json.loads(COVERAGE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    stocks = payload.get("stocks", {})
    return stocks if isinstance(stocks, dict) else {}


def write_coverage(coverage: dict[str, dict[str, object]]) -> None:
    """寫入股數 coverage。"""
    COVERAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    COVERAGE_PATH.write_text(
        json.dumps(
            {
                "updated_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
                "stocks": coverage,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def backfill_coverage(
    cfg, stock_ids: list[str], coverage: dict[str, dict[str, object]] | None = None
) -> dict[str, dict[str, object]]:
    """用既有 raw cache 回填 coverage；沒有資料的股票也算已查。"""
    if coverage is None:
        coverage = {}
    client = FinMindClient(cfg)
    existing = pd.read_parquet(OUTPUT) if OUTPUT.is_file() else pd.DataFrame()
    counts = (
        existing.groupby(existing["stock_id"].astype(str)).size().to_dict()
        if not existing.empty
        else {}
    )
    checked_at = datetime.now().astimezone().isoformat(timespec="seconds")
    for stock_id in sorted({str(item) for item in stock_ids}):
        cache = client.cache_path("TaiwanStockShareholding", stock_id)
        if not cache.is_file():
            continue
        coverage[stock_id] = {
            "checked_at": checked_at,
            "status": "ok",
            "row_count": int(counts.get(stock_id, 0)),
            "error": None,
            "source": "cache_backfill",
        }
    return coverage


def fetch_shareholding(
    cfg, stock_ids: list[str], *, coverage: dict[str, dict[str, object]] | None = None
) -> pd.DataFrame:
    client = FinMindClient(cfg)
    rows: list[dict[str, object]] = []
    if coverage is None:
        coverage = {}
    for position, stock_id in enumerate(sorted({str(item) for item in stock_ids}), start=1):
        before = len(rows)
        try:
            data = client.fetch("TaiwanStockShareholding", stock_id)
        except RateLimitError as exc:
            coverage[stock_id] = {
                "checked_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
                "status": "rate_limited",
                "row_count": len(rows) - before,
                "error": str(exc),
            }
            print(f"  rate limited at {stock_id}: {exc}", flush=True)
            break
        except FinMindError as exc:
            coverage[stock_id] = {
                "checked_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
                "status": "skipped",
                "row_count": len(rows) - before,
                "error": str(exc),
            }
            print(f"  skip {stock_id}: {exc}", flush=True)
            continue
        for row in data:
            shares = row.get("NumberOfSharesIssued")
            if shares in (None, ""):
                continue
            try:
                value = int(float(shares))
            except (TypeError, ValueError):
                continue
            rows.append(
                {
                    "stock_id": stock_id,
                    "date": row.get("date"),
                    "shares": value,
                    "declare_date": row.get("RecentlyDeclareDate"),
                }
            )
        coverage[stock_id] = {
            "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "status": "ok",
            "row_count": len(rows) - before,
            "error": None,
        }
        if position % 50 == 0:
            print(f"  shareholding progress: {position}/{len(stock_ids)}", flush=True)
    frame = pd.DataFrame(rows, columns=["stock_id", "date", "shares", "declare_date"])
    if frame.empty:
        return frame
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date", "shares"])
    frame = frame.loc[frame["shares"] > 0]
    return frame.drop_duplicates(["stock_id", "date"], keep="last").sort_values(
        ["stock_id", "date"]
    ).reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取逐日發行股數")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--stocks", default=None)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--refresh", action="store_true", help="忽略 coverage，重新檢查所有指定股票"
    )
    parser.add_argument(
        "--backfill-coverage",
        action="store_true",
        help="用既有 raw cache 回填 coverage（不呼叫 API）",
    )
    args = parser.parse_args()
    cfg = load_config()
    if args.stocks:
        ids = [item.strip() for item in args.stocks.split(",") if item.strip()]
    else:
        path = (
            PROJECT_ROOT / "config" / "pilot_universe.csv"
            if args.pilot
            else PROJECT_ROOT / "config" / "full_universe_candidates.csv"
        )
        ids = pd.read_csv(path, dtype={"stock_id": "string"})["stock_id"].astype(str).tolist()
    if args.limit > 0:
        ids = ids[: args.limit]
    with run_log(
        "governance_shares",
        trigger="schedule",
        metadata={
            "stocks": len(ids),
            "refresh": args.refresh,
            "backfill": args.backfill_coverage,
        },
    ) as logger:
        coverage = load_coverage()
        if args.backfill_coverage:
            with logger.step("backfill_coverage", "clean"):
                coverage = backfill_coverage(cfg, ids, coverage)
                write_coverage(coverage)
            logger.finish(
                counts={
                    "requested": len(ids),
                    "coverage": len(coverage),
                    "backfilled": sum(
                        1
                        for item in coverage.values()
                        if item.get("source") == "cache_backfill"
                    ),
                },
                artifacts=[str(COVERAGE_PATH)],
            )
            print(
                f"coverage backfill：{len(coverage):,} 檔已查（{len(ids):,} 檔候選）",
                flush=True,
            )
            return
        if not args.refresh:
            ids = [
                stock_id
                for stock_id in ids
                if coverage.get(stock_id, {}).get("status") != "ok"
            ]
        if not ids:
            print("shareholding: all requested stocks covered", flush=True)
            logger.finish(counts={"requested": 0})
            return
        print(
            f"shareholding: {len(ids):,} stocks "
            f"(coverage {len(coverage):,} checked)",
            flush=True,
        )
        with logger.step("fetch_shareholding", "fetch"):
            frame = fetch_shareholding(cfg, ids, coverage=coverage)
        with logger.step("write_shareholding", "clean"):
            write_coverage(coverage)
            if not frame.empty:
                if OUTPUT.is_file():
                    existing = pd.read_parquet(OUTPUT)
                    frame = pd.concat([existing, frame], ignore_index=True)
                    frame = frame.drop_duplicates(
                        ["stock_id", "date"], keep="last"
                    ).sort_values(["stock_id", "date"])
                OUTPUT.parent.mkdir(parents=True, exist_ok=True)
                frame.to_parquet(OUTPUT, index=False)
        logger.finish(
            counts={
                "requested": len(ids),
                "coverage": len(coverage),
                "rows": int(len(frame)) if not frame.empty else 0,
                "stocks": int(frame["stock_id"].nunique()) if not frame.empty else 0,
            },
            artifacts=[str(COVERAGE_PATH), str(OUTPUT)],
        )
        if frame.empty:
            print("no shareholding fetched; keep existing output", flush=True)
            return
        print(
            f"wrote {OUTPUT} ({len(frame):,} rows, "
            f"{frame.stock_id.nunique():,} stocks)",
            flush=True,
        )


if __name__ == "__main__":
    main()
