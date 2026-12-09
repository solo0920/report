"""公司行動事件表：減資、分割、面額變更。

資料來源以 FinMind 為主：
- TaiwanStockCapitalReductionReferencePrice（2011 起；逐檔）
- TaiwanStockSplitPrice
- TaiwanStockParValueChange（2020 起）

本模組只建立事件表，不直接修改價格；`_adjust_prices()` 會使用事件表的
before/after 參考價。發行股數只作交叉檢查，不用來反推調整因子。
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT, Config, load_config
from src.ingest.finmind import FinMindClient, FinMindError, RateLimitError
from src.obs.runlog import run as run_log

ACTIONS_PATH = PROJECT_ROOT / "data" / "clean" / "corporate_actions.parquet"
COVERAGE_PATH = PROJECT_ROOT / "data" / "clean" / "corporate_actions_coverage.json"
CAPITAL_REDUCTION = "TaiwanStockCapitalReductionReferencePrice"
SPLIT_PRICE = "TaiwanStockSplitPrice"
PAR_VALUE = "TaiwanStockParValueChange"
ACTION_COLUMNS = [
    "stock_id",
    "event_date",
    "action_type",
    "before_price",
    "after_price",
    "reason",
    "source",
]


def _records(
    rows: list[dict[str, Any]],
    *,
    stock_id: str,
    action_type: str,
    before_key: str,
    after_key: str,
    reason_key: str,
    source: str,
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for row in rows:
        date = row.get("date")
        before = row.get(before_key)
        after = row.get(after_key)
        if not date or before in (None, "") or after in (None, ""):
            continue
        try:
            before_price = float(before)
            after_price = float(after)
        except (TypeError, ValueError):
            continue
        if before_price <= 0 or after_price <= 0:
            continue
        output.append(
            {
                "stock_id": str(stock_id),
                "event_date": date,
                "action_type": action_type,
                "before_price": before_price,
                "after_price": after_price,
                "reason": str(row.get(reason_key, "") or ""),
                "source": source,
            }
        )
    return output


def _split_type(value: Any) -> str:
    text = str(value or "").strip().lower()
    if "反" in text or "reverse" in text:
        return "reverse_split"
    return "split"


def load_coverage() -> dict[str, dict[str, Any]]:
    """讀取逐檔 coverage；不存在時回傳空字典。"""
    if not COVERAGE_PATH.is_file():
        return {}
    try:
        payload = json.loads(COVERAGE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    stocks = payload.get("stocks", {})
    return stocks if isinstance(stocks, dict) else {}


def write_coverage(coverage: dict[str, dict[str, Any]]) -> None:
    """寫入 coverage；只記錄已檢查股票。"""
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
    cfg: Config,
    stock_ids: list[str],
    coverage: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """用既有 raw cache 回填 coverage；沒有事件的股票也算已查。"""
    if coverage is None:
        coverage = {}
    client = FinMindClient(cfg)
    actions = load_actions()
    event_counts = (
        actions.groupby(actions["stock_id"].astype(str)).size().to_dict()
        if not actions.empty
        else {}
    )
    checked_at = datetime.now().astimezone().isoformat(timespec="seconds")
    for stock_id in sorted({str(item) for item in stock_ids}):
        cache = client.cache_path(CAPITAL_REDUCTION, stock_id)
        if not cache.is_file():
            continue
        coverage[stock_id] = {
            "checked_at": checked_at,
            "status": "ok",
            "event_count": int(event_counts.get(stock_id, 0)),
            "error": None,
            "source": "cache_backfill",
        }
    return coverage


def fetch_actions(
    cfg: Config,
    stock_ids: list[str],
    *,
    include_market_wide: bool = True,
    coverage: dict[str, dict[str, Any]] | None = None,
) -> pd.DataFrame:
    """抓取公司行動；逐檔抓減資，分割／面額變更抓全市場。"""
    client = FinMindClient(cfg)
    rows: list[dict[str, Any]] = []
    if coverage is None:
        coverage = {}
    for position, stock_id in enumerate(sorted({str(item) for item in stock_ids}), start=1):
        before = len(rows)
        try:
            data = client.fetch(CAPITAL_REDUCTION, stock_id)
            rows.extend(
                _records(
                    data,
                    stock_id=stock_id,
                    action_type="capital_reduction",
                    before_key="ClosingPriceonTheLastTradingDay",
                    after_key="PostReductionReferencePrice",
                    reason_key="ReasonforCapitalReduction",
                    source="finmind_capital_reduction",
                )
            )
            coverage[stock_id] = {
                "checked_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
                "status": "ok",
                "event_count": len(rows) - before,
                "error": None,
            }
        except RateLimitError as exc:
            coverage[stock_id] = {
                "checked_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
                "status": "rate_limited",
                "event_count": len(rows) - before,
                "error": str(exc),
            }
            print(f"  rate limited at capital reduction {stock_id}: {exc}", flush=True)
            break
        except FinMindError as exc:
            coverage[stock_id] = {
                "checked_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
                "status": "skipped",
                "event_count": len(rows) - before,
                "error": str(exc),
            }
            print(f"  skip capital reduction {stock_id}: {exc}", flush=True)
        if position % 50 == 0:
            print(f"  capital reduction progress: {position}/{len(stock_ids)}", flush=True)

    if include_market_wide:
        try:
            data = client.fetch(SPLIT_PRICE, "", with_dates=False)
            for row in data:
                normalized = _records(
                    [row],
                    stock_id=str(row.get("stock_id", "")),
                    action_type=_split_type(row.get("type")),
                    before_key="before_price",
                    after_key="after_price",
                    reason_key="type",
                    source="finmind_split",
                )
                rows.extend(normalized)
        except RateLimitError as exc:
            print(f"  skip split price (rate limited): {exc}", flush=True)
        except FinMindError as exc:
            print(f"  skip split price: {exc}", flush=True)
        try:
            data = client.fetch(PAR_VALUE, "", with_dates=True)
            for row in data:
                rows.extend(
                    _records(
                        [row],
                        stock_id=str(row.get("stock_id", "")),
                        action_type="par_value_change",
                        before_key="before_close",
                        after_key="after_ref_close",
                        reason_key="stock_name",
                        source="finmind_par_value",
                    )
                )
        except RateLimitError as exc:
            print(f"  skip par value change (rate limited): {exc}", flush=True)
        except FinMindError as exc:
            print(f"  skip par value change: {exc}", flush=True)

    frame = pd.DataFrame(rows, columns=ACTION_COLUMNS)
    if frame.empty:
        return frame
    frame["event_date"] = pd.to_datetime(frame["event_date"], errors="coerce")
    frame = frame.dropna(subset=["stock_id", "event_date", "before_price", "after_price"])
    frame = frame.loc[
        (frame["before_price"] > 0)
        & (frame["after_price"] > 0)
        & (frame["stock_id"].str.len() > 0)
    ]
    frame = frame.drop_duplicates(
        subset=["stock_id", "event_date", "action_type"], keep="last"
    ).sort_values(["stock_id", "event_date", "action_type"])
    return frame.reset_index(drop=True)


def write_actions(frame: pd.DataFrame) -> None:
    if ACTIONS_PATH.is_file():
        existing = pd.read_parquet(ACTIONS_PATH)
        frame = pd.concat([existing, frame], ignore_index=True)
        frame = frame.drop_duplicates(
            subset=["stock_id", "event_date", "action_type"], keep="last"
        )
    ACTIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(ACTIONS_PATH, index=False)
    print(f"wrote {ACTIONS_PATH} ({len(frame):,} rows)", flush=True)


def load_actions() -> pd.DataFrame:
    """讀取已建立的公司行動表；不存在時回傳空表。"""
    if not ACTIONS_PATH.is_file():
        return pd.DataFrame(columns=ACTION_COLUMNS)
    frame = pd.read_parquet(ACTIONS_PATH)
    frame["event_date"] = pd.to_datetime(frame["event_date"])
    return frame


def main() -> None:
    parser = argparse.ArgumentParser(description="建立公司行動事件表")
    parser.add_argument("--pilot", action="store_true", help="使用 pilot 宇宙")
    parser.add_argument("--all", action="store_true", help="使用完整宇宙候選清單")
    parser.add_argument("--stocks", default=None, help="逗號分隔的股票代號")
    parser.add_argument("--limit", type=int, default=0, help="限制股票數；0 為全部")
    parser.add_argument("--no-market-wide", action="store_true", help="不抓分割／面額變更")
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
        stock_ids = [item.strip() for item in args.stocks.split(",") if item.strip()]
    else:
        path = (
            PROJECT_ROOT / "config" / "pilot_universe.csv"
            if args.pilot
            else PROJECT_ROOT / "config" / "full_universe_candidates.csv"
        )
        frame = pd.read_csv(path, dtype={"stock_id": "string"})
        stock_ids = frame["stock_id"].astype(str).tolist()
    if args.limit > 0:
        stock_ids = stock_ids[: args.limit]
    with run_log(
        "governance_actions",
        trigger="schedule",
        metadata={
            "stocks": len(stock_ids),
            "refresh": args.refresh,
            "backfill": args.backfill_coverage,
        },
    ) as logger:
        coverage = load_coverage()
        if args.backfill_coverage:
            with logger.step("backfill_coverage", "clean"):
                coverage = backfill_coverage(cfg, stock_ids, coverage)
                write_coverage(coverage)
            logger.finish(
                counts={
                    "requested": len(stock_ids),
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
                f"coverage backfill：{len(coverage):,} 檔已查 "
                f"（{len(stock_ids):,} 檔候選）",
                flush=True,
            )
            return
        if not args.refresh:
            stock_ids = [
                stock_id
                for stock_id in stock_ids
                if coverage.get(stock_id, {}).get("status") != "ok"
            ]
        if not stock_ids:
            print("corporate actions: all requested stocks covered", flush=True)
            logger.finish(counts={"requested": 0})
            return
        print(
            f"corporate actions: {len(stock_ids):,} stocks "
            f"(coverage {len(coverage):,} checked)",
            flush=True,
        )
        with logger.step("fetch_actions", "fetch"):
            actions = fetch_actions(
                cfg,
                stock_ids,
                include_market_wide=not args.no_market_wide,
                coverage=coverage,
            )
        with logger.step("write_coverage_actions", "clean"):
            write_coverage(coverage)
            if not actions.empty:
                write_actions(actions)
        logger.finish(
            counts={
                "requested": len(stock_ids),
                "coverage": len(coverage),
                "events": int(len(actions)),
                "stocks_with_events": int(actions["stock_id"].nunique())
                if not actions.empty
                else 0,
            },
            artifacts=[str(COVERAGE_PATH), str(ACTIONS_PATH)],
        )
        if actions.empty:
            print(
                "no corporate actions fetched; keep existing file unchanged",
                flush=True,
            )
            return
        print(actions.groupby(["source", "action_type"]).size().to_string(), flush=True)


if __name__ == "__main__":
    main()
