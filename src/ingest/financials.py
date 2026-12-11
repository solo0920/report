"""抓取與清洗三大財務報表（個股頁財務分析用）。

使用方式：
    uv run python -m src.ingest.financials --limit 10
    uv run python -m src.ingest.financials --all

輸出 `data/clean/financial_statements.parquet`（long format）。
財報只有期別、沒有可驗證公告日；Q29 未解決前，個股頁只作描述性揭露，不用於回測。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import Config, load_config
from src.ingest.finmind import FinMindClient, FinMindError, RateLimitError, load_universe
from src.schemas import FINANCIAL_STATEMENTS, validate_table

DATASETS = {
    "TaiwanStockFinancialStatements": "income",
    "TaiwanStockBalanceSheet": "balance",
    "TaiwanStockCashFlowsStatement": "cashflow",
}


def download_financials(
    cfg: Config,
    universe: pd.DataFrame,
    *,
    limit: int | None = None,
    progress_path: Path | None = None,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """逐檔抓取三大報表；limit 限制本次新增股票數。

    start/end 可覆寫研究期間，供獨立的 holdout 財報 ingest 使用；預設仍讀
    config 的 data.start_date／data.end_date，不改變研究資料路徑。
    """
    ordered = universe.copy()
    ordered["_priority"] = (ordered["group"] == "delisted").astype(int)
    ordered = ordered.sort_values(["_priority", "stock_id"], ascending=[False, True]).drop(
        columns="_priority"
    )
    client = FinMindClient(cfg, start=start, end=end)
    progress_file = progress_path or cfg.resolve_path("data.raw_dir") / "financial_progress.json"
    progress: dict[str, Any] = {
        "total": len(ordered),
        "completed": 0,
        "failed": {},
        "rate_limited": False,
        "current": None,
    }
    collected: dict[str, dict[str, list[dict[str, Any]]]] = {}
    new_fetched = 0
    for position, row in enumerate(ordered.itertuples(index=False), start=1):
        stock_id = str(row.stock_id)
        cached = all(client.cache_path(dataset, stock_id).is_file() for dataset in DATASETS)
        if limit is not None and not cached and new_fetched >= limit:
            break
        progress["current"] = f"{stock_id} {row.name}"
        print(f"[{position}/{len(ordered)}] {stock_id} {row.name}", flush=True)
        try:
            stock_data = {
                dataset: client.fetch(dataset, stock_id) for dataset in DATASETS
            }
            collected[stock_id] = stock_data
            progress["completed"] += 1
            if not cached:
                new_fetched += 1
        except RateLimitError as exc:
            progress["failed"][stock_id] = str(exc)
            progress["rate_limited"] = True
            print(f"  RATE LIMITED：{exc}", flush=True)
            break
        except Exception as exc:  # noqa: BLE001 - 單檔失敗不中斷
            progress["failed"][stock_id] = str(exc)
            print(f"  FAILED {stock_id}: {exc}", flush=True)
        progress_file.parent.mkdir(parents=True, exist_ok=True)
        progress_file.write_text(
            json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    progress["current"] = None
    progress_file.write_text(
        json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return collected


def build_financial_table(collected: dict[str, dict[str, list[dict[str, Any]]]]) -> pd.DataFrame:
    """將原始報表轉為 long table。"""
    frames: list[pd.DataFrame] = []
    for stock_id, stock_data in collected.items():
        for dataset, statement in DATASETS.items():
            rows = stock_data.get(dataset, [])
            if not rows:
                continue
            frame = pd.DataFrame(rows)
            frame["stock_id"] = stock_id
            frame["statement"] = statement
            frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
            frame["value"] = pd.to_numeric(frame.get("value"), errors="coerce")
            frame["origin_name"] = frame.get("origin_name")
            frames.append(
                frame.loc[:, ["stock_id", "date", "statement", "type", "value", "origin_name"]]
            )
    if not frames:
        raise FinMindError("沒有抓到任何財務報表")
    table = pd.concat(frames, ignore_index=True)
    table["stock_id"] = table["stock_id"].astype("string")
    table["statement"] = table["statement"].astype("string")
    table["type"] = table["type"].astype("string")
    table["origin_name"] = table["origin_name"].astype("string")
    table = table.dropna(subset=["date", "type"]).drop_duplicates(
        subset=["stock_id", "date", "statement", "type"], keep="last"
    )
    validate_table(table, FINANCIAL_STATEMENTS)
    return table


def run_financial_ingest(cfg: Config, *, limit: int | None = None) -> pd.DataFrame:
    """抓取 pilot 宇宙財報並寫出 clean parquet。"""
    universe = load_universe(cfg.resolve_path("data.universe_file"))
    collected = download_financials(cfg, universe, limit=limit)
    table = build_financial_table(collected)
    output = cfg.resolve_path("paths.clean_dir") / "financial_statements.parquet"
    output.parent.mkdir(parents=True, exist_ok=True)
    from src.data.io import atomic_to_parquet

    atomic_to_parquet(table, output)
    print(f"寫出 {output}（{len(table):,} rows）", flush=True)
    return table


def main() -> None:
    """CLI 入口。"""
    parser = argparse.ArgumentParser(description="抓取三大財務報表")
    parser.add_argument("--limit", type=int, default=None, help="本次新增股票數；預設全部")
    parser.add_argument("--all", action="store_true", help="抓取全部 pilot 宇宙")
    args = parser.parse_args()
    cfg = load_config()
    limit = None if args.all else args.limit
    run_financial_ingest(cfg, limit=limit)


if __name__ == "__main__":
    main()
