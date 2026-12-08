"""FinMind 資料抓取入口（pilot 宇宙）。

使用方式：
    uv run python -m src.ingest.run
    uv run python -m src.ingest.run --version dev

輸出（data/clean/）：
    security_master.parquet, monthly_revenue.parquet, daily_prices.parquet,
    institutional_flows.parquet, daily_valuation.parquet, benchmark_index.parquet
以及 reports/<version>/data_quality.md。
"""

from __future__ import annotations

import argparse

from src.config import load_config
from src.ingest.finmind import run_ingest


def main() -> None:
    """依 config 抓取並清洗 pilot 宇宙資料。"""
    parser = argparse.ArgumentParser(description="FinMind 資料抓取與清洗")
    parser.add_argument("--version", default=None, help="結果版本目錄，例：dev")
    args = parser.parse_args()
    cfg = load_config()
    tables = run_ingest(cfg, version=args.version)
    print(
        "完成："
        f"{tables['security_master']['stock_id'].nunique()} 檔股票、"
        f"{len(tables['daily_prices']):,} 筆日行情、"
        f"{len(tables['monthly_revenue']):,} 筆月營收、"
        f"{len(tables['benchmark_index']):,} 筆 TAIEX 報酬指數",
        flush=True,
    )


if __name__ == "__main__":
    main()
