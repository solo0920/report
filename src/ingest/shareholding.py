"""抓取逐日發行股數，供總市值與 Size 因子使用。

資料集：TaiwanStockShareholding
- NumberOfSharesIssued = 總發行股數，不是自由流通股數。
- 只用來計算總市值；公司行動仍以官方參考價事件表為準。
"""

from __future__ import annotations

import argparse

import pandas as pd

from src.config import PROJECT_ROOT, load_config
from src.ingest.finmind import FinMindClient, FinMindError, RateLimitError

OUTPUT = PROJECT_ROOT / "data" / "clean" / "shareholding.parquet"


def fetch_shareholding(cfg, stock_ids: list[str]) -> pd.DataFrame:
    client = FinMindClient(cfg)
    rows: list[dict[str, object]] = []
    for position, stock_id in enumerate(sorted({str(item) for item in stock_ids}), start=1):
        try:
            data = client.fetch("TaiwanStockShareholding", stock_id)
        except RateLimitError as exc:
            print(f"  rate limited at {stock_id}: {exc}", flush=True)
            break
        except FinMindError as exc:
            print(f"  skip {stock_id}: {exc}", flush=True)
            continue
        for row in data:
            shares = row.get("NumberOfSharesIssued")
            if shares in (None, ""):
                continue
            try:
                value = int(float(shares))
            except (TypeError, ValueError):
                continue
            rows.append(
                {
                    "stock_id": stock_id,
                    "date": row.get("date"),
                    "shares": value,
                    "declare_date": row.get("RecentlyDeclareDate"),
                }
            )
        if position % 50 == 0:
            print(f"  shareholding progress: {position}/{len(stock_ids)}", flush=True)
    frame = pd.DataFrame(rows, columns=["stock_id", "date", "shares", "declare_date"])
    if frame.empty:
        return frame
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date", "shares"])
    frame = frame.loc[frame["shares"] > 0]
    return frame.drop_duplicates(["stock_id", "date"], keep="last").sort_values(
        ["stock_id", "date"]
    ).reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取逐日發行股數")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--stocks", default=None)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    cfg = load_config()
    if args.stocks:
        ids = [item.strip() for item in args.stocks.split(",") if item.strip()]
    else:
        path = (
            PROJECT_ROOT / "config" / "pilot_universe.csv"
            if args.pilot
            else PROJECT_ROOT / "config" / "full_universe_candidates.csv"
        )
        ids = pd.read_csv(path, dtype={"stock_id": "string"})["stock_id"].astype(str).tolist()
    if args.limit > 0:
        ids = ids[: args.limit]
    print(f"shareholding: {len(ids):,} stocks", flush=True)
    frame = fetch_shareholding(cfg, ids)
    if frame.empty:
        print("no shareholding fetched; keep existing output", flush=True)
        return
    if OUTPUT.is_file():
        existing = pd.read_parquet(OUTPUT)
        frame = pd.concat([existing, frame], ignore_index=True)
        frame = frame.drop_duplicates(["stock_id", "date"], keep="last").sort_values(
            ["stock_id", "date"]
        )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(OUTPUT, index=False)
    print(f"wrote {OUTPUT} ({len(frame):,} rows, {frame.stock_id.nunique():,} stocks)", flush=True)


if __name__ == "__main__":
    main()
