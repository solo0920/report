"""完整宇宙候選清單（Stage 3 起點）。

只建立上市櫃股票候選清單；真正 point-in-time 宇宙仍需逐日以當時上市／下市狀態過濾，
且需補齊每檔歷史價格與月營收。資料抓取受 FinMind 免費層限制，需分批續傳。
"""

from __future__ import annotations

import argparse
import re
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT, Config, load_config
from src.ingest.finmind import FinMindClient

_CODE_RE = re.compile(r"^\d{4}$")
_EXCLUDED_PREFIXES = ("00",)


def build_full_candidates(
    info_rows: list[dict[str, Any]],
    delisted_rows: list[dict[str, Any]],
    *,
    start_date: str = "2013-01-01",
) -> pd.DataFrame:
    """由 FinMind 全市場清單與下市清單建立候選股票池。

    輸入：`TaiwanStockInfo`、`TaiwanStockDelisting` 的 raw rows。
    輸出：stock_id、name、industry、market、status、delisting_date、source。
    注意：這不是 point-in-time 宇宙；listing date 仍需由第一筆行情／月營收近似。
    """
    current: dict[str, dict[str, Any]] = {}
    for row in info_rows:
        stock_id = str(row.get("stock_id", "")).strip()
        market = str(row.get("type", "")).strip().lower()
        if not _CODE_RE.fullmatch(stock_id) or stock_id.startswith(_EXCLUDED_PREFIXES):
            continue
        if market not in {"twse", "tpex"}:
            continue
        existing = current.get(stock_id)
        if existing is None or str(row.get("date", "")) > existing.get("_date", ""):
            current[stock_id] = {
                "stock_id": stock_id,
                "name": row.get("stock_name"),
                "industry": row.get("industry_category"),
                "market": market,
                "status": "current",
                "delisting_date": None,
                "source": "TaiwanStockInfo",
                "_date": str(row.get("date", "")),
            }
    delisted: dict[str, dict[str, Any]] = {}
    cutoff = pd.Timestamp(start_date)
    for row in delisted_rows:
        stock_id = str(row.get("stock_id", "")).strip()
        if not _CODE_RE.fullmatch(stock_id) or stock_id.startswith(_EXCLUDED_PREFIXES):
            continue
        stamp = pd.to_datetime(row.get("date"), errors="coerce")
        if pd.isna(stamp) or stamp < cutoff:
            continue
        delisted[stock_id] = {
            "stock_id": stock_id,
            "name": row.get("stock_name"),
            "industry": None,
            "market": None,
            "status": "delisted",
            "delisting_date": stamp.strftime("%Y-%m-%d"),
            "source": "TaiwanStockDelisting",
        }
    merged = {**current, **delisted}
    for row in merged.values():
        row.pop("_date", None)
    frame = pd.DataFrame(merged.values())
    if frame.empty:
        return pd.DataFrame(
            columns=["stock_id", "name", "industry", "market", "status", "delisting_date", "source"]
        )
    frame = frame.sort_values(["status", "stock_id"]).reset_index(drop=True)
    return frame


def fetch_full_candidates(cfg: Config, *, start_date: str | None = None) -> pd.DataFrame:
    """抓取全市場 metadata，建立候選清單（不抓個股歷史資料）。"""
    client = FinMindClient(cfg)
    print("[universe] 抓取 TaiwanStockInfo", flush=True)
    info = client.fetch("TaiwanStockInfo", with_dates=False)
    print(f"[universe] {len(info):,} rows", flush=True)
    print("[universe] 抓取 TaiwanStockDelisting", flush=True)
    delisted = client.fetch("TaiwanStockDelisting", with_dates=False)
    print(f"[universe] {len(delisted):,} rows", flush=True)
    frame = build_full_candidates(
        info,
        delisted,
        start_date=start_date or str(cfg.get("sample.in_sample_start", "2013-01-01")),
    )
    return frame


def main() -> None:
    """CLI 入口：寫出 data/universe/full_candidates.csv。"""
    parser = argparse.ArgumentParser(description="建立完整宇宙候選清單")
    parser.add_argument("--start", default="2013-01-01", help="下市股起始日")
    args = parser.parse_args()
    cfg = load_config()
    frame = fetch_full_candidates(cfg, start_date=args.start)
    output = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False)
    print(
        f"候選 {len(frame):,} 檔（current {int((frame['status'] == 'current').sum()):,}、"
        f"delisted {int((frame['status'] == 'delisted').sum()):,}）→ {output}",
        flush=True,
    )


if __name__ == "__main__":
    main()
