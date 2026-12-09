"""True-gap classifier：把 >11% 報酬逐筆標記 verdict 與證據。

原則：
- 原始價與還原價分開看。
- 漲跌幅門檻依日期：2015-06-01 前 7%，之後 10%。
- 停牌、DR、ETF 只當標籤，不單獨放行。
- 不自動刪除；輸出 CSV／JSON／Markdown 供人工複核。
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT
from src.obs.runlog import run as run_log

LIMIT_CHANGE = pd.Timestamp("2015-06-01")
ADJ_THRESHOLD = 0.11


def limit_rate(date: pd.Timestamp) -> float:
    """台股漲跌幅：2015-06-01 前 7%，之後 10%。"""
    return 0.07 if pd.Timestamp(date) < LIMIT_CHANGE else 0.10


def tick_size(price: float) -> float:
    """台股 tick size 的近似值。"""
    if price < 10:
        return 0.01
    if price < 50:
        return 0.05
    if price < 100:
        return 0.10
    if price < 500:
        return 0.50
    if price < 1000:
        return 1.00
    return 5.00


def _limit_prices(prev_close: float, date: pd.Timestamp) -> tuple[float, float, float]:
    if prev_close <= 0:
        return float("nan"), float("nan"), float("nan")
    rate = limit_rate(date)
    tick = tick_size(prev_close)
    up = round(prev_close * (1 + rate) / tick) * tick
    down = round(prev_close * (1 - rate) / tick) * tick
    return up, down, tick


def _latest_raw(stock_id: str) -> pd.DataFrame:
    directory = PROJECT_ROOT / "data" / "raw" / "finmind" / "TaiwanStockPrice"
    files = sorted(directory.glob(f"{stock_id}_*.json"))
    if not files:
        return pd.DataFrame()
    try:
        data = json.loads(files[-1].read_text(encoding="utf-8")).get("data", [])
    except (OSError, json.JSONDecodeError):
        return pd.DataFrame()
    frame = pd.DataFrame(data)
    if "date" not in frame or "close" not in frame:
        return pd.DataFrame()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    for column in ("open", "max", "min", "close", "Trading_Volume"):
        if column in frame:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["date"]).drop_duplicates("date").set_index("date")
    return frame.sort_index()


def _load_actions(clean_dir: Path) -> pd.DataFrame:
    candidates = [
        clean_dir / "corporate_actions.parquet",
        clean_dir / "governance" / "corporate_actions.parquet",
        PROJECT_ROOT / "data" / "clean" / "corporate_actions.parquet",
    ]
    path = next((item for item in candidates if item.is_file()), None)
    if path is None:
        return pd.DataFrame()
    frame = pd.read_parquet(path)
    frame["event_date"] = pd.to_datetime(frame["event_date"], errors="coerce")
    return frame.dropna(subset=["event_date"])


def _load_dividends(stock_ids: set[str]) -> pd.DataFrame:
    directory = PROJECT_ROOT / "data" / "raw" / "finmind" / "TaiwanStockDividendResult"
    rows: list[dict[str, Any]] = []
    for stock_id in stock_ids:
        files = sorted(directory.glob(f"{stock_id}_*.json"))
        if not files:
            continue
        try:
            data = json.loads(files[-1].read_text(encoding="utf-8")).get("data", [])
        except (OSError, json.JSONDecodeError):
            continue
        for row in data:
            if row.get("date"):
                rows.append(
                    {
                        "stock_id": stock_id,
                        "event_date": row.get("date"),
                        "before_price": row.get("before_price"),
                        "after_price": row.get("after_price"),
                        "dividend_type": row.get("stock_or_cache_dividend"),
                    }
                )
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    frame["event_date"] = pd.to_datetime(frame["event_date"], errors="coerce")
    frame["before_price"] = pd.to_numeric(frame["before_price"], errors="coerce")
    frame["after_price"] = pd.to_numeric(frame["after_price"], errors="coerce")
    return frame.dropna(subset=["event_date", "before_price", "after_price"])


def _nearest(
    frame: pd.DataFrame, stock_id: str, date: pd.Timestamp, days: int = 5
) -> pd.DataFrame:
    if frame.empty:
        return frame
    subset = frame.loc[frame["stock_id"].astype(str) == stock_id]
    if subset.empty:
        return subset
    return subset.loc[(subset["event_date"] - date).abs() <= pd.Timedelta(days=days)]


def classify_event(
    *,
    stock_id: str,
    name: str,
    date: pd.Timestamp,
    raw_prev: float,
    raw_open: float,
    raw_high: float,
    raw_low: float,
    raw_close: float,
    volume: float,
    gap_days: int | None,
    adj_ret: float,
    raw_ret: float,
    market: str,
    industry: str,
    listing_date: pd.Timestamp | None,
    actions: pd.DataFrame,
    dividends: pd.DataFrame,
    first_5d: bool = False,
    pre_listing: bool = False,
) -> dict[str, Any]:
    """回傳單一事件的 verdict、evidence 與 action。"""
    upper, lower, tick = _limit_prices(raw_prev, date)
    beyond = (
        raw_prev > 0
        and pd.notna(raw_close)
        and (
            (pd.notna(upper) and raw_close > upper + tick / 2)
            or (pd.notna(lower) and raw_close < lower - tick / 2)
        )
    )
    zero = raw_prev <= 0 or pd.isna(raw_close) or raw_close <= 0
    near_action = _nearest(actions, stock_id, date)
    near_dividend = _nearest(dividends, stock_id, date)
    near_listing = bool(first_5d)
    is_dr = "DR" in name or "存託" in industry
    is_etf = stock_id.startswith("00")
    tags = []
    if zero:
        tags.append("zero_price")
    if pre_listing:
        tags.append("pre_listing")
    if gap_days is not None and gap_days >= 5:
        tags.append("trade_gap")
    if beyond:
        tags.append("beyond_limit")
    if near_listing:
        tags.append("near_listing")
    if is_dr:
        tags.append("dr")
    if is_etf:
        tags.append("etf")

    evidence = [
        f"raw {raw_prev:.2f}→{raw_close:.2f} ({raw_ret:+.1%})" if raw_prev > 0 and pd.notna(raw_close) else "raw 缺值",
        f"adj {adj_ret:+.1%}",
        f"limit {limit_rate(date):.0%}",
    ]
    if pd.notna(upper):
        evidence.append(f"limit {lower:.2f}–{upper:.2f}")
    if gap_days:
        evidence.append(f"gap {gap_days}d")

    verdict = "unexplained"
    action = "investigate"
    confidence = "low"

    if zero:
        verdict = "data_gap_zero_price"
        action = "fix_adjustment"
        confidence = "high"
    elif pre_listing:
        verdict = "pre_listing_emerging"
        action = "keep"
        confidence = "medium"
    elif not near_action.empty:
        row = near_action.iloc[0]
        evidence.append(
            f"action {row.event_date.date()} {row.action_type} "
            f"{row.before_price}→{row.after_price}"
        )
        expected = float(row.after_price)
        reference_ok = (
            pd.notna(raw_close)
            and expected > 0
            and abs(float(raw_close) - expected) / expected <= 0.10
        )
        adjusted_ok = pd.isna(adj_ret) or abs(adj_ret) <= ADJ_THRESHOLD
        if reference_ok or adjusted_ok:
            verdict = f"known_{row.action_type}"
            action = "keep"
            confidence = "high"
        else:
            verdict = "adjustment_error_after_action"
            action = "fix_adjustment"
            confidence = "medium"
    elif not near_dividend.empty:
        row = near_dividend.iloc[0]
        evidence.append(
            f"dividend {row.event_date.date()} {row.before_price}→{row.after_price}"
            f" ({getattr(row, 'dividend_type', '')})"
        )
        expected = float(row.after_price)
        reference_ok = (
            pd.notna(raw_close)
            and expected > 0
            and abs(float(raw_close) - expected) / expected <= 0.10
        )
        adjusted_ok = pd.isna(adj_ret) or abs(adj_ret) <= ADJ_THRESHOLD
        dividend_type = str(getattr(row, "dividend_type", "") or "")
        if "權" in dividend_type and not adjusted_ok:
            verdict = "known_stock_dividend"
            action = "keep"
            confidence = "medium"
        elif reference_ok or adjusted_ok:
            verdict = "known_dividend"
            action = "keep"
            confidence = "high"
        else:
            verdict = "dividend_adjusted_outlier"
            action = "investigate"
            confidence = "medium"
    elif near_listing:
        verdict = "ipo_first_5d"
        action = "keep"
        confidence = "medium"
    elif is_dr or is_etf:
        verdict = "unexplained_special_regime"
        action = "investigate"
        confidence = "low"
    elif gap_days is not None and gap_days >= 5:
        verdict = "unexplained_resumption"
        action = "investigate"
        confidence = "low"
    elif beyond:
        verdict = "unexplained_limit_breach"
        action = "investigate"
        confidence = "low"
    elif abs(adj_ret) > ADJ_THRESHOLD:
        verdict = "unexplained_adjusted"
        action = "investigate"
        confidence = "low"

    return {
        "stock_id": stock_id,
        "name": name,
        "date": date,
        "market": market,
        "industry": industry,
        "adj_ret": adj_ret,
        "raw_ret": raw_ret,
        "raw_prev": raw_prev,
        "raw_open": raw_open,
        "raw_high": raw_high,
        "raw_low": raw_low,
        "raw_close": raw_close,
        "volume": volume,
        "gap_days": gap_days,
        "limit_rate": limit_rate(date),
        "limit_up": upper,
        "limit_down": lower,
        "beyond_limit": beyond,
        "tags": "|".join(tags),
        "verdict": verdict,
        "action": action,
        "confidence": confidence,
        "evidence": "；".join(evidence),
    }


def build_classification(clean_dir: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    prices = pd.read_parquet(clean_dir / "daily_prices.parquet")
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices.sort_values(["stock_id", "date"])
    master = pd.read_parquet(clean_dir / "security_master.parquet")
    candidates = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    industry = pd.Series(dtype="string")
    if candidates.is_file():
        frame = pd.read_csv(candidates, dtype={"stock_id": "string"})
        if {"stock_id", "industry"} <= set(frame.columns):
            industry = frame.set_index("stock_id")["industry"].astype("string")
    actions = _load_actions(clean_dir)
    stock_ids = set(prices["stock_id"].astype(str).unique())
    dividends = _load_dividends(stock_ids)
    rows: list[dict[str, Any]] = []
    zero_price_rows = 0
    zero_price_stocks: set[str] = set()
    for stock_id, group in prices.groupby("stock_id", sort=False):
        stock = str(stock_id)
        raw = _latest_raw(stock)
        if raw.empty:
            continue
        adj = group.set_index("date")["close_adj"]
        zero_mask = raw["close"] <= 0
        if zero_mask.any():
            zero_price_rows += int(zero_mask.sum())
            zero_price_stocks.add(stock)
        raw_ret = raw["close"].pct_change(fill_method=None)
        adj_ret = adj.pct_change(fill_method=None)
        dates = adj.index.intersection(raw.index)
        meta = master.loc[master["stock_id"].astype(str) == stock]
        name = str(meta["name"].iloc[0]) if not meta.empty else stock
        market = str(meta["market"].iloc[0]) if not meta.empty else ""
        listing = meta["listing_date"].iloc[0] if not meta.empty else None
        industry_name = str(industry.get(stock, "")) if not industry.empty else ""
        for date in dates:
            r_ret = raw_ret.get(date)
            a_ret = adj_ret.get(date)
            if pd.isna(r_ret) and pd.isna(a_ret):
                continue
            limit = limit_rate(date)
            row = raw.loc[date]
            prev_index = raw.index.get_loc(date)
            raw_prev = (
                float(raw["close"].iloc[prev_index - 1])
                if prev_index > 0
                else float("nan")
            )
            raw_close_value = float(row.get("close", float("nan")))
            raw_breach = (
                pd.notna(r_ret)
                and raw_prev > 0
                and raw_close_value > 0
                and abs(r_ret) > limit + 0.005
            )
            adj_breach = pd.notna(a_ret) and abs(a_ret) > ADJ_THRESHOLD
            if not raw_breach and not adj_breach:
                continue
            if (raw_prev <= 0 or raw_close_value <= 0) and not adj_breach:
                continue
            prev = prev_index
            prev_date = raw.index[prev - 1] if prev > 0 else None
            gap_days = (date - prev_date).days if prev_date is not None else None
            first_5d = False
            pre_listing = False
            if listing is not None and pd.notna(listing):
                listing_ts = pd.Timestamp(listing)
                if date < listing_ts:
                    pre_listing = True
                else:
                    first_5d = len(
                        raw.index[(raw.index >= listing_ts) & (raw.index <= date)]
                    ) <= 5
            result = classify_event(
                stock_id=stock,
                name=name,
                date=date,
                raw_prev=raw_prev,
                raw_open=float(row.get("open", float("nan"))),
                raw_high=float(row.get("max", float("nan"))),
                raw_low=float(row.get("min", float("nan"))),
                raw_close=float(row.get("close", float("nan"))),
                volume=float(row.get("Trading_Volume", 0) or 0),
                gap_days=gap_days,
                adj_ret=float(a_ret) if pd.notna(a_ret) else float("nan"),
                raw_ret=float(r_ret) if pd.notna(r_ret) else float("nan"),
                market=market,
                industry=industry_name,
                listing_date=listing,
                actions=actions,
                dividends=dividends,
                first_5d=first_5d,
                pre_listing=pre_listing,
            )
            result["event_type"] = (
                "raw+adj"
                if raw_breach and adj_breach
                else "raw"
                if raw_breach
                else "adj"
            )
            rows.append(result)
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame, {"events": 0}
    frame = frame.sort_values("date").reset_index(drop=True)
    summary = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "events": int(len(frame)),
        "stocks": int(frame["stock_id"].nunique()),
        "by_verdict": frame.groupby("verdict").size().to_dict(),
        "by_action": frame.groupby("action").size().to_dict(),
        "by_market": frame.groupby("market").size().to_dict(),
        "unexplained": int(
            frame["verdict"].astype(str).str.startswith("unexplained").sum()
        ),
        "zero_price_rows": zero_price_rows,
        "zero_price_stocks": len(zero_price_stocks),
    }
    return frame, summary


def write_report(frame: pd.DataFrame, summary: dict[str, Any], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output / "gap_classification.csv", index=False, encoding="utf-8-sig")
    (output / "gap_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    top = frame.reindex(frame["adj_ret"].abs().sort_values(ascending=False).index).head(30)
    lines = [
        "# True-gap classification",
        "",
        f"產生時間：{summary.get('generated_at')}",
        f"事件：{summary.get('events', 0):,}；股票：{summary.get('stocks', 0):,}",
        "",
        "## 分類",
        "",
        "| verdict | 筆數 |",
        "|---|---:|",
        *[f"| {key} | {value:,} |" for key, value in summary.get("by_verdict", {}).items()],
        "",
        "## Action",
        "",
        "| action | 筆數 |",
        "|---|---:|",
        *[f"| {key} | {value:,} |" for key, value in summary.get("by_action", {}).items()],
        "",
        "## 最大 30 筆",
        "",
        "| 股票 | 日期 | adj | raw | verdict | action | evidence |",
        "|---|---|---:|---:|---|---|---|",
        *[
            f"| {row.stock_id} {row.name} | {row.date.date()} | {row.adj_ret:+.1%} | "
            f"{row.raw_ret:+.1%} | {row.verdict} | {row.action} | {row.evidence} |"
            for row in top.itertuples(index=False)
        ],
        "",
        "> 停牌、DR、ETF 只作標籤；沒有參考價或其他證據時，仍列 unexplained，不自動放行。",
    ]
    (output / "GAP_REVIEW.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="True-gap classifier")
    parser.add_argument("--clean-dir", default="data/clean_full")
    parser.add_argument("--output", default="reports/data_quality")
    args = parser.parse_args()
    with run_log(
        "gap_classifier",
        trigger="manual",
        metadata={"clean_dir": args.clean_dir},
    ) as logger:
        with logger.step("classify", "validate"):
            frame, summary = build_classification(PROJECT_ROOT / args.clean_dir)
        with logger.step("write_report", "report"):
            write_report(frame, summary, PROJECT_ROOT / args.output)
        logger.finish(
            counts={
                "events": summary.get("events", 0),
                "unexplained": summary.get("unexplained", 0),
                "zero_price_rows": summary.get("zero_price_rows", 0),
            },
            artifacts=[str(PROJECT_ROOT / args.output / "GAP_REVIEW.md")],
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
