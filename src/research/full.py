"""一鍵重跑：資料（快取優先）→ 特徵／報告。

適合在已抓過資料後重建分析；若 FinMind 免費額度不足，會先寫出目前可用的
clean 資料，再以該樣本產生報告，並在 log 中顯示。
"""

from __future__ import annotations

import argparse

from src.config import load_config
from src.ingest.finmind import run_ingest
from src.research.runner import run_main


def main() -> None:
    """CLI 入口。"""
    parser = argparse.ArgumentParser(description="完整重跑：抓取、特徵、報告")
    parser.add_argument("--version", default=None, help="結果版本目錄，例：dev")
    args = parser.parse_args()
    cfg = load_config()
    print("[完整管線] 1/2 抓取資料（快取優先）", flush=True)
    run_ingest(cfg, version=args.version)
    print("[完整管線] 2/2 建立特徵、檢定與報告", flush=True)
    run_main(cfg, version=args.version)


if __name__ == "__main__":
    main()
