"""官方 OpenAPI 每日快照 collector。

只抓最新快照，寫入 `data/official/YYYY-MM-DD/`，不直接覆寫 clean/holdout。
後續由 merge 層用 anchored return 併入研究資料。
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT, load_config

SOURCES = {
    "twse_price": "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
    "tpex_price": "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
    "twse_valuation": "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
    "tpex_valuation": "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis",
    "twse_revenue": "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
}
USER_AGENT = "surp-flow-official/1.0"


def _fetch_json(url: str) -> list[dict[str, Any]]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list):
        raise ValueError(f"官方回應不是 list：{url}")
    return [row for row in payload if isinstance(row, dict)]


def _roc_date(value: Any) -> pd.Timestamp | None:
    text = str(value or "").strip()
    if len(text) == 8 and text.isdigit():
        return pd.Timestamp(f"{text[:4]}-{text[4:6]}-{text[6:8]}")
    if len(text) == 7 and text.isdigit():
        year = int(text[:3]) + 1911
        return pd.Timestamp(f"{year:04d}-{text[3:5]}-{text[5:7]}")
    try:
        return pd.Timestamp(text)
    except (TypeError, ValueError):
        return None


def _roc_month(value: Any) -> pd.Timestamp | None:
    text = str(value or "").strip()
    if len(text) in {5, 6} and text.isdigit():
        year = int(text[:-2]) + 1911
        month = int(text[-2:])
        if 1 <= month <= 12:
            return pd.Timestamp(f"{year:04d}-{month:02d}-01")
    parsed = _roc_date(value)
    return parsed.replace(day=1) if parsed is not None else None


def _number(value: Any) -> float | None:
    text = str(value or "").replace(",", "").replace("+", "").strip()
    if text in {"", "-", "--", "－", "X", "N/A"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def normalize_prices(rows: list[dict[str, Any]], *, source: str, market: str) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for row in rows:
        if source == "twse":
            stock_id = str(row.get("Code") or "").strip()
            date = _roc_date(row.get("Date"))
            open_raw = _number(row.get("OpeningPrice"))
            high_raw = _number(row.get("HighestPrice"))
            low_raw = _number(row.get("LowestPrice"))
            close_raw = _number(row.get("ClosingPrice"))
            volume = _number(row.get("TradeVolume"))
            turnover = _number(row.get("TradeValue"))
            change = _number(row.get("Change"))
        else:
            stock_id = str(row.get("SecuritiesCompanyCode") or "").strip()
            date = _roc_date(row.get("Date"))
            open_raw = _number(row.get("Open"))
            high_raw = _number(row.get("High"))
            low_raw = _number(row.get("Low"))
            close_raw = _number(row.get("Close"))
            volume = _number(row.get("TradingShares"))
            turnover = _number(row.get("TransactionAmount"))
            change = _number(row.get("Change"))
        if not stock_id or date is None or close_raw is None:
            continue
        records.append(
            {
                "stock_id": stock_id,
                "date": date.normalize(),
                "name": str(row.get("Name") or row.get("CompanyName") or "").strip(),
                "market": market,
                "open_raw": open_raw,
                "high_raw": high_raw,
                "low_raw": low_raw,
                "close_raw": close_raw,
                "prev_close_raw": close_raw - change if change is not None else None,
                "volume_shares": volume,
                "turnover_twd": turnover,
                "source": f"{source}_openapi",
            }
        )
    frame = pd.DataFrame(records)
    return frame.drop_duplicates(["stock_id", "date"], keep="last") if not frame.empty else frame


def normalize_valuation(rows: list[dict[str, Any]], *, source: str) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for row in rows:
        if source == "twse":
            stock_id = str(row.get("Code") or "").strip()
            name = str(row.get("Name") or "").strip()
            pbr = _number(row.get("PBratio"))
            per = _number(row.get("PEratio"))
            dividend_yield = _number(row.get("DividendYield"))
        else:
            stock_id = str(row.get("SecuritiesCompanyCode") or "").strip()
            name = str(row.get("CompanyName") or "").strip()
            pbr = _number(row.get("PriceBookRatio"))
            per = _number(row.get("PriceEarningRatio"))
            dividend_yield = _number(row.get("YieldRatio"))
        date = _roc_date(row.get("Date"))
        if not stock_id or date is None:
            continue
        records.append(
            {
                "stock_id": stock_id,
                "date": date.normalize(),
                "name": name,
                "pbr": pbr,
                "per": per,
                "dividend_yield": dividend_yield,
                "source": f"{source}_openapi",
            }
        )
    frame = pd.DataFrame(records)
    return frame.drop_duplicates(["stock_id", "date"], keep="last") if not frame.empty else frame


def normalize_revenue(rows: list[dict[str, Any]]) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for row in rows:
        stock_id = str(row.get("公司代號") or "").strip()
        month = _roc_month(row.get("資料年月"))
        value = _number(row.get("營業收入-當月營收"))
        if not stock_id or month is None or value is None:
            continue
        records.append(
            {
                "stock_id": stock_id,
                "revenue_month": month,
                # TWSE 月營收單位為千元；clean schema 為元。
                "revenue": value * 1000.0,
                "announce_date": None,
                "source": "twse_openapi",
            }
        )
    frame = pd.DataFrame(records)
    return frame.drop_duplicates(["stock_id", "revenue_month"], keep="last") if not frame.empty else frame


def _candidate_ids() -> set[str]:
    """完整候選清單；只用來濾掉權證、牛熊證等非個股代號。"""
    path = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    if not path.is_file():
        return set()
    frame = pd.read_csv(path, dtype={"stock_id": "string"})
    return set(frame["stock_id"].dropna().astype(str))


def _filter_candidates(frame: pd.DataFrame, candidates: set[str]) -> pd.DataFrame:
    if frame.empty or "stock_id" not in frame.columns:
        return frame
    return frame.loc[frame["stock_id"].astype(str).isin(candidates)].reset_index(drop=True)


def _output_root() -> Path:
    configured = str(load_config().get("data.official_dir", "data/official"))
    path = Path(configured).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def collect(
    *,
    output_root: Path | None = None,
    fetcher: Any = None,
    now: pd.Timestamp | str | None = None,
) -> dict[str, Any]:
    """抓取並寫出 staging；回傳 manifest。"""
    fetch = fetcher or _fetch_json
    root = (output_root or _output_root()).expanduser().resolve()
    fetched_at = datetime.now().astimezone().isoformat(timespec="seconds")
    errors: list[str] = []
    payloads: dict[str, list[dict[str, Any]]] = {}
    for key, url in SOURCES.items():
        try:
            payloads[key] = fetch(url)
        except Exception as exc:  # noqa: BLE001 - 單一來源失敗要保留其他來源
            payloads[key] = []
            errors.append(f"{key}: {exc}")

    twse = normalize_prices(payloads["twse_price"], source="twse", market="twse")
    tpex = normalize_prices(payloads["tpex_price"], source="tpex", market="tpex")
    prices = pd.concat([twse, tpex], ignore_index=True) if not twse.empty or not tpex.empty else pd.DataFrame()
    if not prices.empty:
        prices = prices.drop_duplicates(["stock_id", "date"], keep="last")
    twse_valuation = normalize_valuation(payloads["twse_valuation"], source="twse")
    tpex_valuation = normalize_valuation(payloads["tpex_valuation"], source="tpex")
    valuation = (
        pd.concat([twse_valuation, tpex_valuation], ignore_index=True)
        if not twse_valuation.empty or not tpex_valuation.empty
        else pd.DataFrame()
    )
    if not valuation.empty:
        valuation = valuation.drop_duplicates(["stock_id", "date"], keep="last")
    revenue = normalize_revenue(payloads["twse_revenue"])
    candidates = _candidate_ids()
    if candidates:
        prices = _filter_candidates(prices, candidates)
        valuation = _filter_candidates(valuation, candidates)
        revenue = _filter_candidates(revenue, candidates)

    dates = []
    for frame, column in ((prices, "date"), (valuation, "date"), (revenue, "revenue_month")):
        if not frame.empty and column in frame:
            dates.append(pd.to_datetime(frame[column]).max())
    trade_date = max(dates).date().isoformat() if dates else pd.Timestamp(now or datetime.now()).date().isoformat()
    target = root / trade_date
    target.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for name, frame in (("prices", prices), ("valuation", valuation), ("monthly_revenue", revenue)):
        if frame.empty:
            continue
        path = target / f"{name}.parquet"
        frame.to_parquet(path, index=False, compression="zstd")
        try:
            display_path = str(path.relative_to(PROJECT_ROOT))
        except ValueError:
            display_path = str(path)
        outputs[name] = {"rows": int(len(frame)), "path": display_path}
    manifest = {
        "trade_date": trade_date,
        "fetched_at": fetched_at,
        "sources": {key: len(value) for key, value in payloads.items()},
        "outputs": outputs,
        "errors": errors,
        "note": "staging only; not merged into clean/holdout",
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="官方 OpenAPI 每日快照 collector")
    parser.add_argument("--output-root", default=None)
    args = parser.parse_args()
    root = Path(args.output_root).expanduser() if args.output_root else None
    print(json.dumps(collect(output_root=root), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
