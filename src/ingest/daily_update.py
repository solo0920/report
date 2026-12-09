"""每日全市場資料檢查與增量更新。

流程：
1. 檢查 TWSE／TPEx／月營收官方最新日期（必要時才抓 FinMind）。
2. 依 official date 檢查全市場候選；只抓 stale／missing。
3. 更新 clean/holdout。
4. 同步 Parquet base + current。
"""

from __future__ import annotations

import subprocess
import sys

from src.config import load_config
from src.data import partition_store
from src.web.history import _source_check


def main() -> None:
    cfg = load_config()
    limit = int(cfg.get("data.daily_update_limit", 2220))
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
    partition_store.sync()
    print("daily update 完成", flush=True)


if __name__ == "__main__":
    main()
