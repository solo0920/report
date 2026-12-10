"""每日全市場資料檢查與增量更新。

流程：
1. 先抓官方 OpenAPI 最新快照到 staging（不消耗 FinMind 額度）。
2. 檢查 TWSE／TPEx／月營收官方最新日期。
3. 依 official date 檢查全市場候選；只抓 stale／missing。
4. 用官方快照補最新日期／月份，與 FinMind 值做 parity。
5. 同步 Parquet base + current。
"""

from __future__ import annotations

import subprocess
import sys

from src.config import Config, load_config
from src.data import partition_store
from src.ingest import official_daily, official_merge
from src.web.history import _source_check


def _collect_official() -> None:
    """官方快照失敗不阻斷每日更新；FinMind 仍是歷史主來源。"""
    try:
        manifest = official_daily.collect()
        print(
            "official snapshot："
            f"{manifest.get('trade_date')} "
            f"prices={manifest.get('outputs', {}).get('prices', {}).get('rows', 0)} "
            f"valuation={manifest.get('outputs', {}).get('valuation', {}).get('rows', 0)} "
            f"revenue={manifest.get('outputs', {}).get('monthly_revenue', {}).get('rows', 0)}",
            flush=True,
        )
    except Exception as exc:  # noqa: BLE001 - 官方來源失敗時仍要跑 FinMind
        print(f"official snapshot 失敗，跳過：{exc}", flush=True)


def _merge_official(cfg: Config) -> None:
    """把 staging 併入 clean／holdout；失敗時保留 FinMind 結果。"""
    try:
        payload = official_merge.run_merge(cfg)
        tables = payload.get("tables", {})
        counts = {
            name: {
                "new": detail.get("new_rows", 0),
                "matched": detail.get("matched_rows", 0),
                "conflicts": detail.get("conflict_count", 0),
            }
            for name, detail in tables.items()
        }
        print(f"official merge：{counts}", flush=True)
    except Exception as exc:  # noqa: BLE001 - 合併失敗不阻斷排程
        print(f"official merge 失敗，跳過：{exc}", flush=True)


def main() -> None:
    cfg = load_config()
    limit = int(cfg.get("data.daily_update_limit", 2220))
    _collect_official()
    check = _source_check()
    print(
        "official dates："
        f"TWSE={check.get('twse_price_date')} TPEx={check.get('tpex_price_date')} "
        f"revenue={check.get('twse_revenue_month')}",
        flush=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "src.ingest.history_maintenance",
            "--limit",
            str(max(0, limit)),
        ],
        check=False,
    )
    _merge_official(cfg)
    partition_store.sync()
    print("daily update 完成", flush=True)


if __name__ == "__main__":
    main()
