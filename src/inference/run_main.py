"""主版本檢定入口（SPEC 第 7 節）。

執行完整研究流程，輸出到 `reports/<version>/`：
    research_report.md
    research_summary.json
    robustness.json
    data_quality.md（由 ingest 產生）
    figures/*.png
    tables/*.csv（含 universe_stats.csv、q5_contributions.csv）

預設 version 為 `research.output_version`（dev），不得寫入凍結的 `pilot_v0`。
"""

from __future__ import annotations

import argparse

from src.research.runner import run_main


def main() -> None:
    """CLI 入口。"""
    parser = argparse.ArgumentParser(description="主版本檢定與報告")
    parser.add_argument("--version", default=None, help="結果版本目錄，例：dev、pilot_v1_method")
    args = parser.parse_args()
    run_main(version=args.version)


if __name__ == "__main__":
    main()
