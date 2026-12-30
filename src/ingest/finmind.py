"""FinMind 資料抓取與清洗（pilot 宇宙）。

只使用 FinMind API v4 免費層可逐檔取得的資料集：
TaiwanStockPrice、TaiwanStockMonthRevenue、TaiwanStockInstitutionalInvestorsBuySell、
TaiwanStockDividendResult、TaiwanStockPER；另抓 TaiwanStockTotalReturnIndex（TAIEX）
作市場基準。

設計原則：
- 原始 JSON 一律快取在 data/raw/finmind，可重跑、可回溯。
- 宇宙固定於 config/pilot_universe.csv（含歷史下市股），不因目前是否上市而篩選。
- 價格以股利與公司行動（減資／分割／面額變更）的 before/after 參考價做還原；缺少事件時由資料品質報告標記。
- 月營收資料源沒有逐檔公告日，因此主版本採 SPEC 允許的保守進場日（次月 11 日）。
"""

from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT, Config
from src.obs.runlog import record_api, record_wait
from src.report import versions
from src.schemas import (
    BENCHMARK_INDEX,
    DAILY_PRICES,
    DAILY_VALUATION,
    INSTITUTIONAL_FLOWS,
    MONTHLY_REVENUE,
    SECURITY_MASTER,
    validate_table,
)

API_URL = "https://api.finmindtrade.com/api/v4/data"
DATASETS = (
    "TaiwanStockPrice",
    "TaiwanStockMonthRevenue",
    "TaiwanStockInstitutionalInvestorsBuySell",
    "TaiwanStockDividendResult",
    "TaiwanStockPER",
)


class FinMindError(RuntimeError):
    """FinMind 回應錯誤。"""


class RateLimitError(FinMindError):
    """免費層請求額度用完；應稍後重跑（快取會保留）。"""


@dataclass
class FetchProgress:
    total: int
    completed: int = 0
    failed: dict[str, str] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    current: str | None = None
    rate_limited: bool = False
    started_at: str = field(default_factory=lambda: datetime.now().astimezone().isoformat(timespec="seconds"))
    finished_at: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "completed": self.completed,
            "failed": self.failed,
            "skipped": self.skipped,
            "current": self.current,
            "rate_limited": self.rate_limited,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


class FinMindClient:
    """帶快取與退避重試的 FinMind 逐檔抓取器。"""

    def __init__(self, cfg: Config, *, start: str | None = None, end: str | None = None) -> None:
        self.start = str(start or cfg.require("data.start_date"))
        self.end = str(end or cfg.require("data.end_date"))
        self.interval = float(cfg.get("data.request_interval_seconds", 0.35))
        self.max_retries = int(cfg.get("data.max_retries", 4))
        self.raw_dir = cfg.resolve_path("data.raw_dir")
        self._last_request = 0.0

    def fetch(
        self, dataset: str, stock_id: str = "", *, with_dates: bool = True
    ) -> list[dict[str, Any]]:
        """取得資料集；`stock_id` 為空時抓 dataset-level 資料（如全市場清單）。"""
        cache = self.cache_path(dataset, stock_id, with_dates=with_dates)
        if cache.is_file():
            try:
                payload = json.loads(cache.read_text(encoding="utf-8"))
                record_api(duration_ms=0, status=200, cache_hit=True)
                return payload.get("data", [])
            except json.JSONDecodeError:
                cache.unlink(missing_ok=True)

        params: dict[str, str] = {"dataset": dataset}
        if stock_id:
            params["data_id"] = stock_id
        if with_dates:
            params["start_date"] = self.start
            params["end_date"] = self.end
        url = f"{API_URL}?{urllib.parse.urlencode(params)}"
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            started = time.monotonic()
            try:
                with urllib.request.urlopen(url, timeout=60) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                if payload.get("status") != 200:
                    record_api(
                        duration_ms=int((time.monotonic() - started) * 1000),
                        status=500,
                    )
                    message = str(payload.get("msg", "unknown FinMind error"))
                    if "level is free" in message or "sponsor" in message.lower():
                        raise FinMindError(f"{dataset} 不在免費層：{message}")
                    raise FinMindError(message)
                record_api(
                    duration_ms=int((time.monotonic() - started) * 1000), status=200
                )
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(
                    json.dumps(payload, ensure_ascii=False), encoding="utf-8"
                )
                return payload.get("data", [])
            except FinMindError:
                raise
            except urllib.error.HTTPError as exc:
                record_api(
                    duration_ms=int((time.monotonic() - started) * 1000),
                    status=exc.code,
                    rate_limited=exc.code in {402, 429},
                )
                body = ""
                try:
                    body = exc.read().decode("utf-8", errors="ignore")
                except Exception:  # noqa: BLE001
                    pass
                if exc.code in {402, 429} or "frequency" in body.lower() or "limit" in body.lower():
                    raise RateLimitError(
                        f"{dataset}/{stock_id} 免費額度用完（HTTP {exc.code}）；稍後重跑即可續傳"
                    ) from exc
                last_error = exc
                if attempt == self.max_retries:
                    break
                wait = min(60, 3 * (2 ** (attempt - 1)))
                print(f"  retry {dataset}/{stock_id} in {wait}s: {exc}", flush=True)
                record_wait("retry", wait * 1000)
                time.sleep(wait)
            except (urllib.error.URLError, TimeoutError) as exc:
                record_api(
                    duration_ms=int((time.monotonic() - started) * 1000), status=0
                )
                last_error = exc
                if attempt == self.max_retries:
                    break
                wait = min(60, 3 * (2 ** (attempt - 1)))
                print(f"  retry {dataset}/{stock_id} in {wait}s: {exc}", flush=True)
                record_wait("retry", wait * 1000)
                time.sleep(wait)
            except json.JSONDecodeError as exc:
                record_api(
                    duration_ms=int((time.monotonic() - started) * 1000), status=0
                )
                last_error = exc
                if attempt == self.max_retries:
                    break
                record_wait("retry", 2000)
                time.sleep(2)
        raise FinMindError(f"{dataset}/{stock_id} 抓取失敗：{last_error}")

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.interval:
            time.sleep(self.interval - elapsed)
        self._last_request = time.monotonic()

    def cache_path(
        self, dataset: str, stock_id: str = "", *, with_dates: bool = True
    ) -> Path:
        """回傳單檔或 dataset-level 快取路徑。"""
        suffix = f"{self.start}_{self.end}" if with_dates else "nodates"
        return self.raw_dir / dataset / f"{stock_id or 'ALL'}_{suffix}.json"

    def has_complete_cache(self, stock_id: str) -> bool:
        """檢查該股票五個資料集是否都已有快取。"""
        return all(self.cache_path(dataset, stock_id).is_file() for dataset in DATASETS)


def load_universe(path: Path) -> pd.DataFrame:
    """讀取固定 pilot 宇宙清單。"""
    frame = pd.read_csv(path, dtype={"stock_id": "string"})
    required = {"stock_id", "name", "industry", "market", "group"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"pilot_universe.csv 缺少欄位：{sorted(missing)}")
    return frame


def stratified_order(
    frame: pd.DataFrame,
    universe: pd.DataFrame,
    cached_ids: set[str],
    *,
    seed: int,
) -> pd.DataFrame:
    """把 frame 依 group×industry 分層排序，優先補代表性不足的層。

    frame 是要排序的候選（可含 stale 或 missing）；universe 是完整候選，
    cached_ids 是目前已有快取的股票。任何前綴都會盡量接近全候選的組成。
    """
    if frame.empty:
        return frame
    cached = universe.loc[universe["stock_id"].astype(str).isin(cached_ids)]
    strata = list(zip(universe["group"].astype(str), universe["industry"].astype(str), strict=True))
    frame_strata = list(
        zip(frame["group"].astype(str), frame["industry"].astype(str), strict=True)
    )
    cached_strata = list(
        zip(cached["group"].astype(str), cached["industry"].astype(str), strict=True)
    )
    full_counts = pd.Series(strata).value_counts()
    cached_counts = pd.Series(cached_strata).value_counts()
    full_share = full_counts / max(1, len(universe))
    cached_share = cached_counts / max(1, len(cached))
    deficit = (full_share - cached_share.reindex(full_counts.index).fillna(0)).clip(lower=0)
    if float(deficit.sum()) <= 0:
        deficit = full_counts.astype(float)
    weights = deficit + 0.01 * full_counts / max(1, full_counts.sum())
    groups: dict[tuple[str, str], list[int]] = {}
    for index, key in zip(frame.index, frame_strata, strict=True):
        groups.setdefault(key, []).append(index)
    rng = random.Random(seed)
    for indexes in groups.values():
        rng.shuffle(indexes)
    keys = [key for key, indexes in groups.items() if indexes]
    order: list[int] = []
    while keys:
        active_weights = [float(weights.get(key, 0.0)) for key in keys]
        if sum(active_weights) <= 0:
            active_weights = [1.0 for _ in keys]
        key = rng.choices(keys, weights=active_weights, k=1)[0]
        indexes = groups[key]
        order.append(indexes.pop())
        if not indexes:
            keys.remove(key)
    return frame.loc[order]


def _stratified_rest(
    universe: pd.DataFrame,
    cached_ids: set[str],
    *,
    seed: int,
) -> pd.DataFrame:
    """依 group×industry 分層排序尚未快取的股票。"""
    rest = universe.loc[~universe["stock_id"].astype(str).isin(cached_ids)].copy()
    return stratified_order(rest, universe, cached_ids, seed=seed)

def download_universe(
    cfg: Config,
    universe: pd.DataFrame,
    *,
    progress_path: Path | None = None,
    limit: int | None = None,
    new_only: bool = False,
    preserve_order: bool = False,
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """抓取宇宙內每檔股票的所有資料集，並記錄進度。

    依 group×industry 分層、優先補代表性不足的層；同層內用固定 seed 隨機。
    `limit` 限制本次新增抓取的股票數（已快取者不計）。`new_only=True` 時只處理
    尚未完整快取的股票，不載入既有快取，供分批抓取使用。
    `preserve_order=True` 時維持呼叫端給定的順序（例如優先群組），不再重分層。
    """
    ordered = universe.copy()
    client = FinMindClient(cfg)
    cached_ids = {
        stock_id
        for stock_id in ordered["stock_id"].astype(str)
        if client.has_complete_cache(stock_id)
    }
    cached = ordered.loc[ordered["stock_id"].astype(str).isin(cached_ids)]
    seed = int(cfg.get("data.fetch_seed", 20261209))
    rest = _stratified_rest(universe, cached_ids, seed=seed)
    if preserve_order:
        ordered = universe.copy()
        if new_only:
            ordered = ordered.loc[~ordered["stock_id"].astype(str).isin(cached_ids)]
        target_total = (
            min(len(ordered), limit) if limit is not None and new_only else len(ordered)
        )
    elif new_only:
        ordered = rest
        target_total = min(len(rest), limit) if limit is not None else len(rest)
    else:
        ordered = pd.concat([cached, rest], ignore_index=True)
        target_total = len(cached) + (
            min(len(rest), limit) if limit is not None else len(rest)
        )
    progress = FetchProgress(total=int(target_total))
    progress_file = (
        progress_path
        if progress_path is not None
        else cfg.resolve_path("data.raw_dir") / "progress.json"
    )
    progress_file.parent.mkdir(parents=True, exist_ok=True)

    collected: dict[str, dict[str, list[dict[str, Any]]]] = {}
    new_fetched = 0
    for position, row in enumerate(ordered.itertuples(index=False), start=1):
        stock_id = str(row.stock_id)
        already_cached = stock_id in cached_ids
        if not already_cached and limit is not None and new_fetched >= limit:
            break
        progress.current = f"{stock_id} {row.name}"
        print(f"[{position}/{target_total}] {stock_id} {row.name}", flush=True)
        stock_data: dict[str, list[dict[str, Any]]] = {}
        try:
            for dataset in DATASETS:
                stock_data[dataset] = client.fetch(dataset, stock_id)
            if not stock_data["TaiwanStockPrice"] or not stock_data["TaiwanStockMonthRevenue"]:
                progress.skipped.append(f"{stock_id} {row.name}：缺少價格或月營收")
                collected[stock_id] = stock_data
            else:
                collected[stock_id] = stock_data
            progress.completed += 1
            if not already_cached:
                new_fetched += 1
        except RateLimitError as exc:
            progress.failed[stock_id] = str(exc)
            progress.rate_limited = True
            print(f"  RATE LIMITED：{exc}", flush=True)
            break
        except Exception as exc:  # noqa: BLE001 - 逐檔失敗不中斷整批
            progress.failed[stock_id] = str(exc)
            print(f"  FAILED {stock_id}: {exc}", flush=True)
        progress_file.write_text(
            json.dumps(progress.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )

    progress.current = None
    progress.finished_at = datetime.now().astimezone().isoformat(timespec="seconds")
    progress_file.write_text(
        json.dumps(progress.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return collected


def download_benchmark(cfg: Config) -> list[dict[str, Any]]:
    """抓取市場基準（TAIEX 報酬指數）；單一資料集，走同一快取與限流。"""
    client = FinMindClient(cfg)
    dataset = str(cfg.get("data.benchmark.dataset", "TaiwanStockTotalReturnIndex"))
    data_id = str(cfg.get("data.benchmark.data_id", "TAIEX"))
    rows = client.fetch(dataset, data_id)
    if not rows:
        raise FinMindError(f"基準指數 {dataset}/{data_id} 沒有資料")
    return rows


def build_benchmark_table(cfg: Config, rows: list[dict[str, Any]]) -> pd.DataFrame:
    """將 FinMind 基準指數轉為 benchmark_index schema。"""
    frame = pd.DataFrame(rows)
    required = {"date", "price"}
    missing = required.difference(frame.columns)
    if missing:
        raise FinMindError(f"基準指數缺少欄位：{sorted(missing)}")
    frame["date"] = pd.to_datetime(frame["date"])
    frame["close"] = pd.to_numeric(frame["price"], errors="coerce")
    frame = frame.dropna(subset=["date", "close"]).sort_values("date")
    frame = frame.drop_duplicates(subset=["date"], keep="last")
    frame["index_id"] = str(cfg.get("data.benchmark.index_id", "TAIEX_TR"))
    frame = frame.loc[:, ["index_id", "date", "close"]].reset_index(drop=True)
    validate_table(frame, BENCHMARK_INDEX)
    return frame


def build_clean_tables(
    cfg: Config,
    universe: pd.DataFrame,
    collected: dict[str, dict[str, list[dict[str, Any]]]],
    *,
    actions: pd.DataFrame | None = None,
    zero_price_missing: bool = True,
) -> dict[str, pd.DataFrame]:
    """將原始 JSON 轉為專案 schema 定義的 clean 表。

    `actions` 與 `zero_price_missing` 只供研究對照；預設行為不變。
    """
    meta = universe.set_index("stock_id")
    corporate_actions = actions if actions is not None else _load_corporate_actions()
    price_frames: list[pd.DataFrame] = []
    revenue_frames: list[pd.DataFrame] = []
    flow_frames: list[pd.DataFrame] = []
    valuation_frames: list[pd.DataFrame] = []
    master_rows: list[dict[str, Any]] = []

    for stock_id, stock_data in collected.items():
        stock_actions = (
            corporate_actions.loc[corporate_actions["stock_id"].astype(str) == stock_id]
            if not corporate_actions.empty
            else None
        )
        prices = _clean_prices(
            stock_id,
            stock_data.get("TaiwanStockPrice", []),
            stock_data.get("TaiwanStockDividendResult", []),
            stock_actions,
            zero_price_missing=zero_price_missing,
        )
        if prices.empty:
            continue
        price_frames.append(prices)

        revenue = _clean_revenue(
            stock_id,
            stock_data.get("TaiwanStockMonthRevenue", []),
            end_date=str(cfg.get("data.end_date", "")) or None,
        )
        if not revenue.empty:
            revenue_frames.append(revenue)

        flows = _clean_flows(
            stock_id, stock_data.get("TaiwanStockInstitutionalInvestorsBuySell", [])
        )
        if not flows.empty:
            flow_frames.append(flows)

        valuation = _clean_valuation(stock_id, stock_data.get("TaiwanStockPER", []))
        if not valuation.empty:
            valuation_frames.append(valuation)

        row = meta.loc[stock_id]
        first_date = prices["date"].min()
        last_date = prices["date"].max()
        delisted = str(row.get("group", "")) == "delisted"
        master_rows.append(
            {
                "stock_id": stock_id,
                "name": str(row.get("name", "")),
                "market": str(row.get("market", "twse")),
                "listing_date": first_date,
                "delisting_date": (last_date + pd.Timedelta(days=1)) if delisted else pd.NaT,
            }
        )

    master = pd.DataFrame(master_rows)
    master["stock_id"] = master["stock_id"].astype("string")
    master["name"] = master["name"].astype("string")
    master["market"] = master["market"].astype("string")
    master["listing_date"] = pd.to_datetime(master["listing_date"])
    master["delisting_date"] = pd.to_datetime(master["delisting_date"])

    prices_all = pd.concat(price_frames, ignore_index=True) if price_frames else pd.DataFrame()
    revenue_all = pd.concat(revenue_frames, ignore_index=True) if revenue_frames else pd.DataFrame()
    flows_all = pd.concat(flow_frames, ignore_index=True) if flow_frames else pd.DataFrame()
    valuation_all = (
        pd.concat(valuation_frames, ignore_index=True) if valuation_frames else pd.DataFrame()
    )

    tables = {
        "security_master": master,
        "monthly_revenue": revenue_all,
        "daily_prices": prices_all,
        "institutional_flows": flows_all,
        "daily_valuation": valuation_all,
    }
    for name, frame, schema in (
        ("security_master", master, SECURITY_MASTER),
        ("monthly_revenue", revenue_all, MONTHLY_REVENUE),
        ("daily_prices", prices_all, DAILY_PRICES),
        ("institutional_flows", flows_all, INSTITUTIONAL_FLOWS),
        ("daily_valuation", valuation_all, DAILY_VALUATION),
    ):
        validate_table(frame, schema)
        print(f"  {name}: {len(frame):,} rows", flush=True)
    return tables


def _clean_prices(
    stock_id: str,
    rows: list[dict[str, Any]],
    dividends: list[dict[str, Any]],
    actions: pd.DataFrame | None = None,
    *,
    zero_price_missing: bool = True,
) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    for column in ("open", "max", "min", "close"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame["Trading_Volume"] = pd.to_numeric(frame["Trading_Volume"], errors="coerce")
    frame = frame.dropna(subset=["date"]).sort_values("date")
    if zero_price_missing:
        # 價格 0 代表缺值／暫停交易，不可當成真實價格；保留日期但轉成 NaN，
        # 讓日報酬在缺口後為 NaN，而不是跨缺口產生假報酬。
        for column in ("open", "max", "min", "close"):
            frame.loc[frame[column] <= 0, column] = pd.NA
    else:
        # 舊行為：直接移除零價格／零成交量列（只供 ablation 對照）。
        frame = frame[
            (frame["close"] > 0) & (frame["Trading_Volume"].fillna(0.0) > 0)
        ]
    if frame["close"].notna().sum() == 0:
        return pd.DataFrame()

    raw_close = frame["close"].copy()
    raw_open = frame["open"].copy()
    previous_close = raw_close.shift(1)
    open_limit_up = (raw_open >= previous_close * 1.095 - 1e-9).fillna(False)
    open_limit_down = (raw_open <= previous_close * 0.905 + 1e-9).fillna(False)

    frame = _adjust_prices(frame, dividends, actions)
    frame["stock_id"] = stock_id
    frame["volume_shares"] = (
        pd.to_numeric(frame["Trading_Volume"], errors="coerce").fillna(0.0).astype(float)
    )
    frame["turnover_twd"] = (
        pd.to_numeric(frame["Trading_money"], errors="coerce").fillna(0.0).astype(float)
    )
    frame["open_limit_up"] = open_limit_up.to_numpy(dtype=bool)
    frame["open_limit_down"] = open_limit_down.to_numpy(dtype=bool)
    frame = frame.rename(
        columns={
            "open": "open_adj",
            "max": "high_adj",
            "min": "low_adj",
            "close": "close_adj",
        }
    )
    return frame.loc[
        :,
        [
            "stock_id",
            "date",
            "open_adj",
            "high_adj",
            "low_adj",
            "close_adj",
            "volume_shares",
            "turnover_twd",
            "open_limit_up",
            "open_limit_down",
        ],
    ].reset_index(drop=True)


def _load_corporate_actions() -> pd.DataFrame:
    """讀取獨立建立的公司行動表；不存在時回傳空表。"""
    path = PROJECT_ROOT / "data" / "clean" / "corporate_actions.parquet"
    if not path.is_file():
        return pd.DataFrame()
    frame = pd.read_parquet(path)
    if "event_date" in frame.columns:
        frame["event_date"] = pd.to_datetime(frame["event_date"])
    return frame


def _adjust_prices(
    frame: pd.DataFrame,
    dividends: list[dict[str, Any]],
    corporate_actions: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """以官方參考價的 before/after 比例，將歷史價格乘上累積還原因子。

    事件優先序：減資／面額變更／分割 > 除權息。同一天若同時有公司行動與
    除權息，只採用公司行動的官方參考價，避免重複調整。
    """
    events: list[dict[str, Any]] = []
    for row in dividends:
        if not row.get("date"):
            continue
        events.append(
            {
                "event_date": row.get("date"),
                "before_price": row.get("before_price"),
                "after_price": row.get("after_price"),
                "action_type": "dividend",
                "source": "finmind_dividend",
            }
        )
    if corporate_actions is not None and not corporate_actions.empty:
        for row in corporate_actions.to_dict("records"):
            events.append(
                {
                    "event_date": row.get("event_date"),
                    "before_price": row.get("before_price"),
                    "after_price": row.get("after_price"),
                    "action_type": row.get("action_type"),
                    "source": row.get("source"),
                }
            )
    if not events:
        return frame
    actions = pd.DataFrame(events)
    actions["event_date"] = pd.to_datetime(actions["event_date"], errors="coerce")
    actions["before_price"] = pd.to_numeric(actions["before_price"], errors="coerce")
    actions["after_price"] = pd.to_numeric(actions["after_price"], errors="coerce")
    actions = actions.dropna(subset=["event_date", "before_price", "after_price"])
    actions = actions[(actions["before_price"] > 0) & (actions["after_price"] > 0)]
    if actions.empty:
        return frame

    priority = {
        "capital_reduction": 3,
        "par_value_change": 3,
        "split": 3,
        "reverse_split": 3,
        "dividend": 1,
    }
    actions["_priority"] = actions["action_type"].map(priority).fillna(0)
    actions = actions.sort_values(["event_date", "_priority"], ascending=[True, False])
    actions = actions.drop_duplicates(subset=["event_date"], keep="first")
    actions = actions.sort_values("event_date", ascending=False)
    for action in actions.itertuples(index=False):
        factor = float(action.after_price) / float(action.before_price)
        mask = frame["date"] < action.event_date
        if not mask.any():
            continue
        for column in ("open", "max", "min", "close"):
            frame.loc[mask, column] = frame.loc[mask, column] * factor
    return frame


def _clean_revenue(
    stock_id: str,
    rows: list[dict[str, Any]],
    *,
    end_date: str | None = None,
) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    frame["revenue"] = pd.to_numeric(frame["revenue"], errors="coerce")
    frame["revenue_month"] = pd.to_datetime(
        {
            "year": pd.to_numeric(frame["revenue_year"], errors="coerce"),
            "month": pd.to_numeric(frame["revenue_month"], errors="coerce"),
            "day": 1,
        }
    )
    frame = frame.dropna(subset=["revenue_month", "revenue"])
    limit = pd.Timestamp("2024-12-01")
    if end_date:
        end_timestamp = pd.Timestamp(end_date)
        if end_timestamp > pd.Timestamp("2025-01-01"):
            limit = end_timestamp.to_period("M").to_timestamp()
    frame = frame.loc[
        (frame["revenue_month"] >= pd.Timestamp("2010-01-01"))
        & (frame["revenue_month"] <= limit)
    ]
    frame = frame.drop_duplicates(subset=["revenue_month"], keep="last")
    frame["stock_id"] = stock_id
    frame["announce_date"] = pd.NaT
    return frame.loc[:, ["stock_id", "revenue_month", "revenue", "announce_date"]].reset_index(
        drop=True
    )


def _clean_flows(stock_id: str, rows: list[dict[str, Any]]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    frame["net"] = (
        pd.to_numeric(frame["buy"], errors="coerce").fillna(0.0)
        - pd.to_numeric(frame["sell"], errors="coerce").fillna(0.0)
    )
    foreign = frame.loc[
        frame["name"].isin(["Foreign_Investor", "Foreign_Dealer_Self"])
    ].groupby("date")["net"].sum()
    trust = frame.loc[frame["name"] == "Investment_Trust"].groupby("date")["net"].sum()
    combined = pd.concat(
        {"foreign_net_shares": foreign, "trust_net_shares": trust}, axis=1
    ).fillna(0.0)
    combined.index.name = "date"
    combined = combined.reset_index()
    combined["stock_id"] = stock_id
    return combined.loc[
        :, ["stock_id", "date", "foreign_net_shares", "trust_net_shares"]
    ].reset_index(drop=True)


def _clean_valuation(stock_id: str, rows: list[dict[str, Any]]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    frame["pbr"] = pd.to_numeric(frame.get("PBR"), errors="coerce")
    frame["per"] = pd.to_numeric(frame.get("PER"), errors="coerce")
    frame["dividend_yield"] = pd.to_numeric(frame.get("dividend_yield"), errors="coerce")
    frame = frame.dropna(subset=["date"]).drop_duplicates(subset=["date"], keep="last")
    frame["stock_id"] = stock_id
    return frame.loc[
        :, ["stock_id", "date", "pbr", "per", "dividend_yield"]
    ].reset_index(drop=True)


def write_clean_tables(
    cfg: Config, tables: dict[str, pd.DataFrame]
) -> dict[str, pd.DataFrame]:
    """寫出 clean tables；2025+ 的列分流到 holdout，回傳研究期間 tables。"""
    from src.data.holdout import holdout_dir, split_frame, write_holdout_tables
    from src.data.io import atomic_to_parquet

    clean_dir = cfg.resolve_path("paths.clean_dir")
    clean_dir.mkdir(parents=True, exist_ok=True)
    holdout_root = holdout_dir() / clean_dir.name
    research_tables: dict[str, pd.DataFrame] = {}
    holdout_tables: dict[str, pd.DataFrame] = {}
    for name, frame in tables.items():
        research, holdout = split_frame(frame)
        research_tables[name] = research
        if not holdout.empty:
            holdout_tables[name] = holdout
        path = clean_dir / f"{name}.parquet"
        atomic_to_parquet(research, path)
        suffix = f"；holdout +{len(holdout):,}" if not holdout.empty else ""
        print(f"  wrote {path} ({len(research):,} rows{suffix})", flush=True)
    if holdout_tables:
        write_holdout_tables(holdout_root, holdout_tables)
    return research_tables


def write_data_quality_report(
    cfg: Config,
    tables: dict[str, pd.DataFrame],
    progress: dict[str, Any],
    version: str | None = None,
    *,
    scope: str = "pilot",
    universe_total: int | None = None,
) -> None:
    """產生 reports/<version>/data_quality.md；scope 控制標題與宇宙說明。"""
    from src.clean.prices import flag_abnormal_returns

    prices = tables["daily_prices"]
    revenues = tables["monthly_revenue"]
    flows = tables["institutional_flows"]
    valuation = tables["daily_valuation"]
    master = tables["security_master"]

    jumps = flag_abnormal_returns(
        prices, float(cfg.get("data_quality.max_abs_daily_return", 0.11))
    )
    revenue_months = revenues.groupby("stock_id")["revenue_month"].agg(["min", "max", "count"])
    flow_days = flows.groupby("stock_id")["date"].count()
    price_days = prices.groupby("stock_id")["date"].count()
    price_range = f"{prices['date'].min().date()} – {prices['date'].max().date()}"
    revenue_range = (
        f"{revenues['revenue_month'].min().date()} – {revenues['revenue_month'].max().date()}"
    )
    flow_range = f"{flows['date'].min().date()} – {flows['date'].max().date()}"
    valuation_range = f"{valuation['date'].min().date()} – {valuation['date'].max().date()}"
    benchmark = tables.get("benchmark_index")
    benchmark_range = (
        f"{benchmark['date'].min().date()} – {benchmark['date'].max().date()}"
        if benchmark is not None and not benchmark.empty
        else "—"
    )
    benchmark_rows = len(benchmark) if benchmark is not None else 0

    if scope == "full":
        title = "資料品質報告（完整宇宙開發中）"
        universe_note = "候選清單 `config/full_universe_candidates.csv`"
        universe_limit = (
            "樣本為完整宇宙候選清單，尚未完成 point-in-time 過濾與全市場抓取。"
        )
        batch_label = "本次批次完成"
    else:
        title = "資料品質報告（Pilot）"
        universe_note = "固定清單 `config/pilot_universe.csv`"
        universe_limit = "樣本為固定 pilot 宇宙，並非完整上市櫃宇宙，存在樣本選擇限制。"
        batch_label = "抓取完成"

    lines = [
        f"# {title}",
        "",
        f"產生時間：{datetime.now().astimezone().isoformat(timespec='seconds')}",
        "",
        "## 宇宙",
        "",
        f"- 樣本股票數：{master['stock_id'].nunique()}（{universe_note}）",
        f"- 其中歷史下市股：{int((master['delisting_date'].notna()).sum())}",
    ]
    if universe_total is not None:
        lines.append(
            f"- 累計快取：{master['stock_id'].nunique():,} / {universe_total:,}"
        )
    lines += [
        f"- {batch_label}：{progress.get('completed', 0)} / {progress.get('total', 0)}",
        f"- 失敗：{len(progress.get('failed', {}))}",
        f"- 跳過：{len(progress.get('skipped', []))}",
        "",
        "## 資料覆蓋",
        "",
        "| 資料表 | 筆數 | 股票數 | 起訖 |",
        "|---|---:|---:|---|",
        f"| 日行情 | {len(prices):,} | {prices['stock_id'].nunique()} | {price_range} |",
        f"| 月營收 | {len(revenues):,} | {revenues['stock_id'].nunique()} | {revenue_range} |",
        f"| 法人 | {len(flows):,} | {flows['stock_id'].nunique()} | {flow_range} |",
        f"| 估值 | {len(valuation):,} | {valuation['stock_id'].nunique()} | {valuation_range} |",
        f"| 基準指數（TAIEX 報酬） | {benchmark_rows:,} | 1 | {benchmark_range} |",
        "",
        "## 月營收覆蓋",
        "",
        f"- 每檔平均月營收筆數：{revenue_months['count'].mean():.1f}",
        f"- 最少：{int(revenue_months['count'].min())} 個月",
        f"- 月營收少於 24 個月的股票數：{int((revenue_months['count'] < 24).sum())}",
        "",
        "## 法人與估值覆蓋",
        "",
        f"- 法人資料平均覆蓋天數：{flow_days.mean():.1f}",
        f"- 行情平均天數：{price_days.mean():.1f}",
        f"- 估值資料平均天數：{valuation.groupby('stock_id')['date'].count().mean():.1f}",
        "",
        "## 價格連續性",
        "",
        f"- 還原後 |日報酬| > {float(cfg.get('data_quality.max_abs_daily_return', 0.11)):.0%} 的筆數：{len(jumps):,}",
        f"- 涉及股票數：{jumps['stock_id'].nunique() if len(jumps) else 0}",
        "",
    ]
    if len(jumps):
        lines += ["前 10 筆異常：", "", "| 股票 | 日期 | 報酬 |", "|---|---|---:|"]
        for row in jumps.nlargest(10, "ret").itertuples(index=False):
            lines.append(f"| {row.stock_id} | {row.date.date()} | {row.ret:.2%} |")
        lines.append("")
    lines += [
        "## 已知限制",
        "",
        "- 資料源沒有逐檔實際公告日，主版本採次月 11 日保守進場。",
        "- 下市日以最後一筆行情日 + 1 天近似；上市日以第一筆行情日近似。",
        "- 還原價以除權息參考價比例調整；未捕捉的減資或特殊企業行動可能留下跳空。",
        f"- {universe_limit}",
        "",
    ]
    failed = progress.get("failed", {})
    if failed:
        lines += ["## 抓取失敗（重跑會從快取續傳）", "", "| 股票 | 原因 |", "|---|---|"]
        for stock_id, reason in list(failed.items())[:15]:
            lines.append(f"| {stock_id} | {reason} |")
        lines.append("")
    path = versions.output_dir(cfg, version) / "data_quality.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"  wrote {path}", flush=True)


def run_ingest(cfg: Config, version: str | None = None) -> dict[str, pd.DataFrame]:
    """完整流程：抓取 → 清洗 → schema 檢查 → 寫出 → 資料品質報告。"""
    universe_path = cfg.resolve_path("data.universe_file")
    universe = load_universe(universe_path)
    print(f"universe: {len(universe)} stocks from {universe_path}", flush=True)
    collected = download_universe(cfg, universe)
    tables = build_clean_tables(cfg, universe, collected)
    print("[benchmark] 抓取 TAIEX 報酬指數", flush=True)
    tables["benchmark_index"] = build_benchmark_table(cfg, download_benchmark(cfg))
    tables = write_clean_tables(cfg, tables)
    progress_path = cfg.resolve_path("data.raw_dir") / "progress.json"
    progress = json.loads(progress_path.read_text(encoding="utf-8")) if progress_path.exists() else {}
    if progress.get("rate_limited") or progress.get("completed", 0) < progress.get("total", 0):
        print(
            "WARNING: FinMind 免費額度中斷或尚未抓完；"
            f"目前只寫出 {progress.get('completed', 0)}/{progress.get('total', 0)} 檔，"
            "請稍後重跑（快取會續傳）",
            flush=True,
        )
    write_data_quality_report(cfg, tables, progress, version=version)
    return tables
