"""主版本檢定入口（SPEC 第 7 節）。

執行完整研究流程，輸出：
    data/features/events.parquet
    data/features/event_returns.parquet
    data/features/monthly_portfolios.parquet
    reports/research_report.md
    reports/research_summary.json
    reports/figures/*.png
    reports/tables/*.csv
"""

from __future__ import annotations

from src.research.runner import run_main


def main() -> None:
    """CLI 入口。"""
    run_main()


if __name__ == "__main__":
    main()
