"""歷史資料維護 API。

提供：
- 全市場標的的資料覆蓋與新舊狀態
- 指定日期的資料覆蓋查詢
- 官方 OpenAPI 最新日期檢查（不消耗 FinMind 額度）
- 更新動作由 `src.web.app` 的白名單 JobManager 執行

本模組只讀取本地 clean／raw 快取與官方 OpenAPI；不執行任意指令。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date as date_cls
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import APIRouter, HTTPException

from src.config import PROJECT_ROOT, Config, load_config
from src.data.priority_groups import priority_groups as load_priority_groups

router = APIRouter()

CHECK_PATH = PROJECT_ROOT / ".run" / "history_check.json"
CANDIDATES_PATH = PROJECT_ROOT / "config" / "full_universe_candidates.csv"

DATASETS = (
    "TaiwanStockPrice",
    "TaiwanStockMonthRevenue",
    "TaiwanStockInstitutionalInvestorsBuySell",
    "TaiwanStockDividendResult",
    "TaiwanStockPER",
)
DATASET_LABELS = {
    "TaiwanStockPrice": "日行情",
    "TaiwanStockMonthRevenue": "月營收",
    "TaiwanStockInstitutionalInvestorsBuySell": "法人",
    "TaiwanStockDividendResult": "股利",
    "TaiwanStockPER": "估值",
}
FINANCIAL_DATASET = "TaiwanStockFinancialStatements"

SOURCES = {
    "twse_price": "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
    "tpex_price": "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
    "twse_revenue": "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
}


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _fetch_json(url: str) -> Any:
    """以標準函式庫抓取官方 OpenAPI；設定 UA 與 timeout。"""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "surp-flow-console/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        return json.loads(response.read().decode("utf-8"))


def _roc_date(value: Any) -> str | None:
    """將民國 `1151207` 或西元 `20261207` 轉成 ISO 日期。"""
    text = str(value or "").strip()
    if re.fullmatch(r"\d{8}", text):
        return f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    match = re.fullmatch(r"(\d{3})(\d{2})(\d{2})", text)
    if not match:
        return None
    year = int(match.group(1)) + 1911
    month = int(match.group(2))
    day = int(match.group(3))
    try:
        return date_cls(year, month, day).isoformat()
    except ValueError:
        return None


def _roc_month(value: Any) -> str | None:
    """將民國年月 `11510` 轉成 `2026-10`。"""
    text = str(value or "").strip()
    match = re.fullmatch(r"(\d{3})(\d{1,2})", text)
    if not match:
        return None
    year = int(match.group(1)) + 1911
    month = int(match.group(2))
    if not 1 <= month <= 12:
        return None
    return f"{year:04d}-{month:02d}"


def _roster() -> pd.DataFrame:
    if not CANDIDATES_PATH.is_file():
        raise HTTPException(status_code=404, detail="找不到 full_universe_candidates.csv")
    frame = pd.read_csv(CANDIDATES_PATH, dtype={"stock_id": "string"})
    for column in ("name", "industry", "market", "status"):
        if column not in frame.columns:
            frame[column] = ""
    return frame.fillna({"name": "", "industry": "", "market": "", "status": "current"})


@lru_cache(maxsize=16)
def _read_parquet(path_text: str, mtime_ns: int) -> pd.DataFrame:
    """以 mtime 當快取鍵；資料更新後自動重讀。"""
    del mtime_ns
    return pd.read_parquet(path_text)


def _data_dir() -> Path:
    full = PROJECT_ROOT / "data" / "clean_full"
    return full if (full / "daily_prices.parquet").is_file() else PROJECT_ROOT / "data" / "clean"


def _table(name: str) -> pd.DataFrame:
    path = _data_dir() / f"{name}.parquet"
    if not path.is_file():
        return pd.DataFrame()
    return _read_parquet(str(path), path.stat().st_mtime_ns)


def _holdout_table(name: str) -> pd.DataFrame:
    """維護頁顯示 2025–2026 已同步資料；僅作 freshness 判斷，不進研究。"""
    from src.data.holdout import holdout_dir

    path = holdout_dir() / "clean_full" / f"{name}.parquet"
    if not path.is_file():
        return pd.DataFrame()
    return _read_parquet(str(path), path.stat().st_mtime_ns)


def _latest_by_stock(frame: pd.DataFrame, column: str) -> dict[str, Any]:
    if frame.empty or "stock_id" not in frame.columns or column not in frame.columns:
        return {}
    values = frame.groupby("stock_id")[column].max()
    return {str(key): value for key, value in values.items()}


def _latest_with_holdout(name: str, column: str) -> dict[str, Any]:
    values = _latest_by_stock(_table(name), column)
    for key, value in _latest_by_stock(_holdout_table(name), column).items():
        if key not in values or pd.isna(values[key]):
            values[key] = value
        elif not pd.isna(value) and pd.Timestamp(value) > pd.Timestamp(values[key]):
            values[key] = value
    return values


def _row_bounds(name: str, column: str) -> tuple[Any, Any]:
    bounds: list[Any] = []
    for frame in (_table(name), _holdout_table(name)):
        if frame.empty or column not in frame.columns:
            continue
        bounds.extend([frame[column].min(), frame[column].max()])
    if not bounds:
        return None, None
    return min(bounds), max(bounds)


def _iso_date(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    try:
        return pd.Timestamp(value).date().isoformat()
    except (TypeError, ValueError):
        return None


def _iso_month(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    try:
        return pd.Timestamp(value).strftime("%Y-%m")
    except (TypeError, ValueError):
        return None


def _next_day(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return (date_cls.fromisoformat(value) + timedelta(days=1)).isoformat()
    except ValueError:
        return None


def _month_end(month_text: str | None) -> str | None:
    if not month_text:
        return None
    try:
        return pd.Period(month_text, freq="M").end_time.date().isoformat()
    except (TypeError, ValueError):
        return None


def _next_month_start(month_text: str | None) -> str | None:
    if not month_text:
        return None
    try:
        return (pd.Period(month_text, freq="M") + 1).start_time.date().isoformat()
    except (TypeError, ValueError):
        return None


def _coverage_start(history_start: str | None, listing_date: str | None) -> str | None:
    values = [value for value in (history_start, listing_date) if value]
    return max(values) if values else None


def _missing_range(
    *,
    last_price: str | None,
    last_institutional: str | None,
    last_valuation: str | None,
    last_revenue: str | None,
    expected_price: str | None,
    expected_revenue: str | None,
    fallback_price_date: str | None,
    fallback_revenue_month: str | None,
    history_start: str | None,
    listing_date: str | None,
    delisting_date: str | None = None,
) -> tuple[str | None, str | None]:
    """計算個股最早缺漏日與最晚應有資料日；區間以本地資料涵蓋期為上限。"""
    start_floor = _coverage_start(history_start, listing_date)
    if delisting_date:
        price_end = delisting_date
        revenue_month = delisting_date[:7]
        revenue_end = min(_month_end(revenue_month) or delisting_date, delisting_date)
    else:
        price_end = expected_price or fallback_price_date
        revenue_month = expected_revenue or fallback_revenue_month
        revenue_end = _month_end(revenue_month) or fallback_price_date

    starts: list[str] = []
    ends: list[str] = []

    def add_price_gap(last: str | None) -> None:
        if not price_end:
            return
        if not last:
            start = start_floor
        elif last < price_end:
            start = _next_day(last)
        else:
            return
        if start and start <= price_end:
            starts.append(start)
            ends.append(price_end)

    add_price_gap(last_price)
    add_price_gap(last_institutional)
    add_price_gap(last_valuation)

    if revenue_month and revenue_end:
        if not last_revenue:
            rev_start = start_floor
        elif last_revenue < revenue_month:
            rev_start = _next_month_start(last_revenue)
        else:
            rev_start = None
        if rev_start and rev_start <= revenue_end:
            starts.append(rev_start)
            ends.append(revenue_end)

    if not starts or not ends:
        return None, None
    start = min(starts)
    end = max(ends)
    if start > end:
        return None, None
    return start, end


def _listing_dates() -> dict[str, str]:
    """個股上市日：優先官方 company_profile，其次 clean security_master。"""
    result: dict[str, str] = {}
    master = _table("security_master")
    if not master.empty and {"stock_id", "listing_date"} <= set(master.columns):
        for row in master[["stock_id", "listing_date"]].itertuples(index=False):
            value = _iso_date(row.listing_date)
            if value:
                result[str(row.stock_id)] = value
    profile_path = (
        PROJECT_ROOT / "data" / "official" / "company_profile" / "twse_listed.parquet"
    )
    if profile_path.is_file():
        profile = _read_parquet(str(profile_path), profile_path.stat().st_mtime_ns)
        if {"stock_id", "listing_date"} <= set(profile.columns):
            for row in profile[["stock_id", "listing_date"]].itertuples(index=False):
                value = _iso_date(row.listing_date)
                if value:
                    result[str(row.stock_id)] = value
    return result


def _cached_ids(cfg: Config) -> dict[str, set[str]]:
    raw = cfg.resolve_path("data.raw_dir")
    result: dict[str, set[str]] = {}
    for dataset in DATASETS + (FINANCIAL_DATASET,):
        directory = raw / dataset
        values: set[str] = set()
        if directory.is_dir():
            for path in directory.glob("*.json"):
                if path.name.startswith("ALL_"):
                    continue
                values.add(path.name.split("_", 1)[0])
        result[dataset] = values
    return result


def _source_check() -> dict[str, Any]:
    previous = _load_check()
    result: dict[str, Any] = {
        "checked_at": _now_iso(),
        "twse_price_date": previous.get("twse_price_date"),
        "tpex_price_date": previous.get("tpex_price_date"),
        "twse_revenue_month": previous.get("twse_revenue_month"),
        "finmind_remote": "not_checked",
        "errors": [],
    }

    jobs = {
        "twse_price": ("TWSE 行情", SOURCES["twse_price"], "date"),
        "tpex_price": ("TPEx 行情", SOURCES["tpex_price"], "date"),
        "twse_revenue": ("TWSE 月營收", SOURCES["twse_revenue"], "month"),
    }
    targets = {
        "twse_price": "twse_price_date",
        "tpex_price": "tpex_price_date",
        "twse_revenue": "twse_revenue_month",
    }
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {
            pool.submit(_fetch_json, url): (key, label, kind)
            for key, (label, url, kind) in jobs.items()
        }
        for future in as_completed(futures):
            key, label, kind = futures[future]
            try:
                rows = future.result()
                values = [
                    _roc_date(row.get("Date")) if kind == "date" else _roc_month(row.get("資料年月"))
                    for row in rows if isinstance(row, dict)
                ]
                result[targets[key]] = max(
                    (value for value in values if value), default=None
                )
            except Exception as exc:  # noqa: BLE001 - 單一來源失敗不中斷其他來源
                result["errors"].append(f"{label}：{exc}")

    _, price_max = _row_bounds("daily_prices", "date")
    result["finmind_local_latest"] = _iso_date(price_max)
    _save_check(result)
    return result


def _load_check() -> dict[str, Any]:
    if not CHECK_PATH.is_file():
        return {}
    try:
        payload = json.loads(CHECK_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _save_check(payload: dict[str, Any]) -> None:
    CHECK_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHECK_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _expected_price(check: dict[str, Any], market: str) -> str | None:
    twse = check.get("twse_price_date")
    tpex = check.get("tpex_price_date")
    if market == "twse":
        return twse or tpex
    if market == "tpex":
        return tpex or twse
    values = [value for value in (twse, tpex) if value]
    return max(values) if values else None


def _status_group(status: str) -> str:
    if status in {"latest", "delisted"}:
        return "latest"
    if status in {"stale", "pending_build", "delisted_partial"}:
        return "stale"
    if status in {"missing", "delisted_missing"}:
        return "missing"
    return "unknown"


def _status_label(status: str) -> str:
    return {
        "latest": "最新",
        "stale": "待更新",
        "missing": "缺資料",
        "pending_build": "待重建",
        "unknown": "未檢查",
        "delisted": "已下市",
        "delisted_partial": "下市資料缺漏",
        "delisted_missing": "下市無資料",
    }.get(status, status)


def _coverage_sets(day_text: str) -> dict[str, set[str]]:
    day = pd.Timestamp(day_text).normalize()
    month = pd.Timestamp(day_text).to_period("M").to_timestamp()

    def ids(name: str, column: str, value: Any) -> set[str]:
        result: set[str] = set()
        for frame in (_table(name), _holdout_table(name)):
            if frame.empty or column not in frame or "stock_id" not in frame:
                continue
            subset = frame.loc[frame[column] == value, "stock_id"]
            result |= {str(item) for item in subset}
        return result

    return {
        "price": ids("daily_prices", "date", day),
        "institutional": ids("institutional_flows", "date", day),
        "valuation": ids("daily_valuation", "date", day),
        "revenue": ids("monthly_revenue", "revenue_month", month),
    }


def _coverage_status(coverage: dict[str, bool]) -> str:
    if all(coverage.values()):
        return "complete"
    if any(coverage.values()):
        return "partial"
    return "none"


def _coverage_label(value: str) -> str:
    return {"complete": "該日完整", "partial": "該日部分", "none": "該日無資料"}.get(value, value)


def _build_rows(check: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = load_config()
    roster = _roster()
    cached = _cached_ids(cfg)
    complete_cached = set.intersection(*(cached[key] for key in DATASETS)) if cached else set()

    last_price = _latest_with_holdout("daily_prices", "date")
    last_inst = _latest_with_holdout("institutional_flows", "date")
    last_val = _latest_with_holdout("daily_valuation", "date")
    last_rev = _latest_with_holdout("monthly_revenue", "revenue_month")
    expected_rev = check.get("twse_revenue_month")
    price_min, price_max = _row_bounds("daily_prices", "date")
    revenue_min, revenue_max = _row_bounds("monthly_revenue", "revenue_month")
    history_start = _iso_date(price_min)
    fallback_price_date = _iso_date(price_max)
    fallback_revenue_month = _iso_month(revenue_max)
    listing_dates = _listing_dates()
    group_memberships = {
        key: {str(member["stock_id"]) for member in group.get("members", [])}
        for key, group in load_priority_groups().items()
    }

    rows: list[dict[str, Any]] = []
    for item in roster.itertuples(index=False):
        stock_id = str(item.stock_id)
        market = str(item.market or "").strip().lower()
        group = str(item.status or "current").strip().lower()
        price = _iso_date(last_price.get(stock_id))
        inst = _iso_date(last_inst.get(stock_id))
        valuation = _iso_date(last_val.get(stock_id))
        revenue = _iso_month(last_rev.get(stock_id))
        delisting = _iso_date(getattr(item, "delisting_date", None))
        cache = {key: stock_id in cached[key] for key in DATASETS}
        complete = stock_id in complete_cached
        financial = stock_id in cached[FINANCIAL_DATASET]
        expected = _expected_price(check, market)

        if group == "delisted":
            if not price and complete:
                status = "pending_build"
            elif not price:
                status = "delisted_missing"
            else:
                status = "delisted"
        elif not price or not revenue:
            status = "pending_build" if complete else "missing"
        elif not expected or not expected_rev:
            status = "unknown"
        elif (
            price < expected
            or not inst
            or inst < expected
            or not valuation
            or valuation < expected
            or revenue < expected_rev
        ):
            status = "stale"
        else:
            status = "latest"

        listing = listing_dates.get(stock_id)
        if status in {"latest", "delisted", "unknown"}:
            missing_start = missing_end = None
        else:
            missing_start, missing_end = _missing_range(
                last_price=price,
                last_institutional=inst,
                last_valuation=valuation,
                last_revenue=revenue,
                expected_price=expected,
                expected_revenue=expected_rev,
                fallback_price_date=fallback_price_date,
                fallback_revenue_month=fallback_revenue_month,
                history_start=history_start,
                listing_date=listing,
                delisting_date=delisting if group == "delisted" else None,
            )

        rows.append(
            {
                "stock_id": stock_id,
                "name": str(item.name or ""),
                "industry": str(item.industry or ""),
                "market": market,
                "group": group,
                "listing_date": listing,
                "delisting_date": delisting,
                "status": status,
                "status_group": _status_group(status),
                "status_label": _status_label(status),
                "last_price_date": price,
                "last_institutional_date": inst,
                "last_valuation_date": valuation,
                "last_revenue_month": revenue,
                "cache": cache,
                "complete_cache": complete,
                "financial_cache": financial,
                "expected_price_date": expected,
                "expected_revenue_month": expected_rev,
                "missing_start": missing_start,
                "missing_end": missing_end,
                "priority_groups": [
                    key for key, members in group_memberships.items() if stock_id in members
                ],
            }
        )
    return rows


def _filter_rows(
    rows: list[dict[str, Any]],
    *,
    query: str,
    market: str,
    group: str,
    status: str,
    preset: str = "all",
) -> list[dict[str, Any]]:
    text = query.strip().lower()
    filtered: list[dict[str, Any]] = []
    for row in rows:
        if text and text not in f"{row['stock_id']} {row['name']}".lower():
            continue
        if market != "all" and row["market"] != market:
            continue
        if group != "all" and row["group"] != group:
            continue
        if status != "all" and row["status_group"] != status:
            continue
        if preset != "all" and preset not in row.get("priority_groups", []):
            continue
        filtered.append(row)
    return filtered


def _priority_group_payload(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """補上成份股名稱與狀態，供 history tabs 的 hover tooltip 使用。"""
    by_id = {row["stock_id"]: row for row in rows}
    result: dict[str, dict[str, Any]] = {}
    for key, group in load_priority_groups().items():
        members: list[dict[str, Any]] = []
        for member in group.get("members", []):
            stock_id = str(member.get("stock_id") or "")
            if not stock_id:
                continue
            row = by_id.get(stock_id)
            members.append(
                {
                    "stock_id": stock_id,
                    "name": str((row or member).get("name") or ""),
                    "status": (row or {}).get("status"),
                    "status_label": (row or {}).get("status_label"),
                }
            )
        result[key] = {
            "key": key,
            "label": group.get("label") or key,
            "description": group.get("description") or "",
            "caveat": group.get("caveat") or "",
            "as_of": group.get("as_of"),
            "source": group.get("source") or "",
            "count": len(members),
            "members": members,
        }
    return result


def _summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"total": len(rows), "latest": 0, "stale": 0, "missing": 0, "unknown": 0}
    for row in rows:
        counts[row["status_group"]] = counts.get(row["status_group"], 0) + 1
    counts["current"] = sum(1 for row in rows if row["group"] == "current")
    counts["delisted"] = sum(1 for row in rows if row["group"] == "delisted")
    return counts


@router.get("/api/history/status")
def history_status(
    query: str = "",
    market: str = "all",
    group: str = "all",
    status: str = "all",
    preset: str = "all",
    day: str | None = None,
    coverage: str = "all",
    sort: str = "priority",
    offset: int = 0,
    limit: int = 100,
) -> dict[str, Any]:
    """回傳全市場資料狀態；可用日期查詢當日覆蓋。"""
    if limit < 1 or limit > 200:
        raise HTTPException(status_code=400, detail="limit 必須介於 1–200")
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset 不可小於 0")
    if market not in {"all", "twse", "tpex"}:
        raise HTTPException(status_code=400, detail="未知市場")
    if group not in {"all", "current", "delisted"}:
        raise HTTPException(status_code=400, detail="未知股票狀態")
    if status not in {"all", "latest", "stale", "missing", "unknown"}:
        raise HTTPException(status_code=400, detail="未知資料狀態")
    group_payload = load_priority_groups()
    if preset != "all" and preset not in group_payload:
        raise HTTPException(status_code=400, detail="未知優先群組")
    if coverage not in {"all", "complete", "partial", "none"}:
        raise HTTPException(status_code=400, detail="未知覆蓋狀態")
    if day:
        try:
            date_cls.fromisoformat(day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="日期格式必須是 YYYY-MM-DD") from exc

    check = _load_check()
    all_rows = _build_rows(check)
    rows = _filter_rows(
        all_rows,
        query=query,
        market=market,
        group=group,
        status=status,
        preset=preset,
    )

    coverage_sets: dict[str, set[str]] | None = None
    if day:
        coverage_sets = _coverage_sets(day)
        for row in rows:
            flags = {
                key: row["stock_id"] in values for key, values in coverage_sets.items()
            }
            row["coverage"] = flags
            row["coverage_status"] = _coverage_status(flags)
            row["coverage_label"] = _coverage_label(row["coverage_status"])
        if coverage != "all":
            rows = [row for row in rows if row["coverage_status"] == coverage]

    rank = {
        "missing": 0,
        "delisted_missing": 0,
        "stale": 1,
        "pending_build": 1,
        "delisted_partial": 1,
        "unknown": 2,
        "latest": 3,
        "delisted": 3,
    }
    if sort == "code":
        rows.sort(key=lambda row: row["stock_id"])
    elif sort == "name":
        rows.sort(key=lambda row: (row["name"], row["stock_id"]))
    else:
        rows.sort(key=lambda row: (rank.get(row["status"], 9), row["stock_id"]))

    total = len(rows)
    page = rows[offset : offset + limit]
    if not page and total == 0:
        message = "沒有符合條件的標的"
    else:
        message = None
    local_latest = check.get("finmind_local_latest")
    _, price_max = _row_bounds("daily_prices", "date")
    if price_max is not None:
        local_latest = _iso_date(price_max)
    return {
        "checked_at": check.get("checked_at"),
        "sources": {
            "twse_price_date": check.get("twse_price_date"),
            "tpex_price_date": check.get("tpex_price_date"),
            "twse_revenue_month": check.get("twse_revenue_month"),
            "finmind_local_latest": local_latest,
            "finmind_remote": check.get("finmind_remote", "not_checked"),
        },
        "errors": check.get("errors", []),
        "summary": _summary(all_rows),
        "filtered_total": total,
        "offset": offset,
        "limit": limit,
        "day": day,
        "coverage": coverage if day else "all",
        "preset": preset,
        "priority_groups": _priority_group_payload(all_rows),
        "message": message,
        "rows": page,
    }


@router.post("/api/history/check")
def history_check() -> dict[str, Any]:
    """檢查 TWSE／TPEx OpenAPI 最新日期；不查 FinMind 遠端以節省額度。"""
    return _source_check()
