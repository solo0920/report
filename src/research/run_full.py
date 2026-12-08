"""完整宇宙研究入口（Stage 3）。

使用方式：
    uv run python -m src.research.run_full --version full_v1_dev
    uv run python -m src.research.run_full --version full_v1_dev --allow-partial

只有在 full clean 已覆蓋足夠股票時才允許正式跑；`--allow-partial` 僅供管線煙霧測試，
不得把 partial 結果當成正式版。
"""

from __future__ import annotations

import argparse

import pandas as pd

from src.config import load_config
from src.research.runner import run_main


def full_config():
    """完整宇宙研究設定；使用獨立的 clean／feature 路徑。"""
    return load_config().with_overrides(
        {
            "paths.clean_dir": "data/clean_full",
            "paths.feature_dir": "data/features_full",
            "data.universe_file": "config/full_universe_candidates.csv",
        }
    )


def main() -> None:
    """CLI 入口。"""
    parser = argparse.ArgumentParser(description="完整宇宙主版本研究")
    parser.add_argument("--version", default="full_v1_dev", help="結果版本目錄")
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="允許 partial clean（僅供管線測試，不得當正式結果）",
    )
    args = parser.parse_args()
    cfg = full_config()
    master_path = cfg.resolve_path("paths.clean_dir") / "security_master.parquet"
    if not master_path.is_file():
        raise SystemExit("找不到 data/clean_full/security_master.parquet；先跑 full_universe")
    master = pd.read_parquet(master_path)
    n_stocks = int(master["stock_id"].nunique())
    if n_stocks < 2000 and not args.allow_partial:
        raise SystemExit(
            f"full clean 只有 {n_stocks} 檔，尚未完成完整宇宙抓取；"
            "請先分批執行 src.ingest.full_universe，或使用 --allow-partial 作煙霧測試"
        )
    if n_stocks < 2000:
        print(f"WARNING: partial universe（{n_stocks} 檔），結果不得凍結", flush=True)
    run_main(cfg, version=args.version)


if __name__ == "__main__":
    main()
