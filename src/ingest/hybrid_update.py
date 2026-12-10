"""歷史資料頁的更新入口：官方快照 + FinMind 補缺。

順序：
1. 抓官方 OpenAPI 最新快照（價格／估值／月營收）。
2. 跑既有的 FinMind 分批維護，補歷史與法人等缺口。
3. 把官方快照併入 clean／holdout，補上 FinMind 這批沒抓到的的最新日期。
"""

from __future__ import annotations

import argparse
import subprocess
import sys

from src.config import Config, load_config
from src.ingest import official_daily, official_merge


def _collect(cfg: Config) -> None:
    try:
        manifest = official_daily.collect()
        outputs = manifest.get("outputs", {})
        print(
            "official snapshot："
            f"{manifest.get('trade_date')} "
            f"prices={outputs.get('prices', {}).get('rows', 0)} "
            f"valuation={outputs.get('valuation', {}).get('rows', 0)} "
            f"revenue={outputs.get('monthly_revenue', {}).get('rows', 0)}",
            flush=True,
        )
    except Exception as exc:  # noqa: BLE001 - 官方來源失敗時仍要跑 FinMind
        print(f"official snapshot 失敗，跳過：{exc}", flush=True)


def _merge(cfg: Config) -> None:
    try:
        payload = official_merge.run_merge(cfg)
        for name, detail in payload.get("tables", {}).items():
            print(
                f"official merge {name}：+{detail.get('new_rows', 0):,}、"
                f"matched={detail.get('matched_rows', 0):,}、"
                f"conflicts={detail.get('conflict_count', 0):,}",
                flush=True,
            )
    except Exception as exc:  # noqa: BLE001 - 合併失敗不阻斷 FinMind 更新
        print(f"official merge 失敗，跳過：{exc}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="官方快照 + FinMind 混合更新")
    parser.add_argument("--limit", type=int, default=55, help="FinMind 本批新增檔數")
    args = parser.parse_args()
    cfg = load_config()
    _collect(cfg)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "src.ingest.history_maintenance",
            "--limit",
            str(max(0, args.limit)),
        ],
        check=False,
    )
    _merge(cfg)
    print("hybrid update 完成", flush=True)


if __name__ == "__main__":
    main()
