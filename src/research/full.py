"""一鍵重跑：資料（快取優先）→ 特徵／報告。

適合在已抓過資料後重建分析；若 FinMind 免費額度不足，會先寫出目前可用的
clean 資料，再以該樣本產生報告，並在 log 中顯示。
"""

from __future__ import annotations

from src.config import load_config
from src.ingest.finmind import run_ingest
from src.research.runner import run_main


def main() -> None:
    """CLI 入口。"""
    cfg = load_config()
    print("[完整管線] 1/2 抓取資料（快取優先）", flush=True)
    run_ingest(cfg)
    print("[完整管線] 2/2 建立特徵、檢定與報告", flush=True)
    run_main(cfg)


if __name__ == "__main__":
    main()
