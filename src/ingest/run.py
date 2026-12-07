"""FinMind 資料抓取入口（pilot 宇宙）。

使用方式：
    uv run python -m src.ingest.run

輸出（data/clean/）：
    security_master.parquet, monthly_revenue.parquet, daily_prices.parquet,
    institutional_flows.parquet, daily_valuation.parquet
以及 reports/data_quality.md。
"""

from __future__ import annotations

from src.config import load_config
from src.ingest.finmind import run_ingest


def main() -> None:
    """依 config 抓取並清洗 pilot 宇宙資料。"""
    cfg = load_config()
    tables = run_ingest(cfg)
    print(
        "完成："
        f"{tables['security_master']['stock_id'].nunique()} 檔股票、"
        f"{len(tables['daily_prices']):,} 筆日行情、"
        f"{len(tables['monthly_revenue']):,} 筆月營收",
        flush=True,
    )


if __name__ == "__main__":
    main()
