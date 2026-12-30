"""本機個股檔案頁 API（Tier 0，僅管理者登入後可用）。

資料只來自 `data/clean/` 與已凍結結果的 `tables/`；不讀 `data/explore/`。
不提供單檔績效、買賣建議或目標價。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from rapidfuzz import fuzz, process

from src.config import PROJECT_ROOT, load_config
from src.indicators.technical import indicator_frame, pivot_points
from src.report import versions
from src.research.financials import financial_analysis
from src.schemas import (
    DAILY_PRICES,
    DAILY_VALUATION,
    FINANCIAL_STATEMENTS,
    INSTITUTIONAL_FLOWS,
    MONTHLY_REVENUE,
    validate_table,
)
from src.strategies.library import (
    generate_signals,
    reset_strategy_override,
    save_strategy_override,
    strategy_detail,
    strategy_regime_table,
    strategy_specs,
)

router = APIRouter()
_CODE_RE = re.compile(r"^[0-9A-Z]{4,6}$")
_MAX_ROWS = 2000


_DATA_CACHE: tuple[tuple[tuple[str, int], ...], dict[str, Any]] | None = None


def _mtime(path: Path) -> int:
    return path.stat().st_mtime_ns if path.is_file() else 0


def _combined(
    pilot: pd.DataFrame,
    full_path: Path | None,
    keys: list[str],
    latest_path: Path | None = None,
) -> pd.DataFrame:
    """依 pilot → clean_full → holdout 順序合併；後者覆蓋同鍵舊列。

    `latest_path` 只供個股頁描述性顯示使用（2025–2026），不得進入研究
    特徵、風險模型或 holdout 驗證。
    """
    frames = [pilot]
    for path in (full_path, latest_path):
        if path is not None and path.is_file():
            frames.append(pd.read_parquet(path))
    combined = pd.concat(frames, ignore_index=True)
    present = [key for key in keys if key in combined.columns]
    if present:
        combined = combined.drop_duplicates(subset=present, keep="last")
        combined = combined.sort_values(present)
    return combined.reset_index(drop=True)


def _data() -> dict[str, Any]:
    """個股頁資料：pilot 為底，clean_full 的最新列覆蓋同鍵舊列。"""
    global _DATA_CACHE
    cfg = load_config()
    clean = cfg.resolve_path("paths.clean_dir")
    full = clean.parent / "clean_full"
    holdout = clean.parent / "holdout" / "clean_full"
    features = cfg.resolve_path("paths.feature_dir")
    paths = {
        "prices": (
            clean / "daily_prices.parquet",
            full / "daily_prices.parquet",
            holdout / "daily_prices.parquet",
        ),
        "revenue": (
            clean / "monthly_revenue.parquet",
            full / "monthly_revenue.parquet",
            holdout / "monthly_revenue.parquet",
        ),
        "flows": (
            clean / "institutional_flows.parquet",
            full / "institutional_flows.parquet",
            holdout / "institutional_flows.parquet",
        ),
        "valuation": (
            clean / "daily_valuation.parquet",
            full / "daily_valuation.parquet",
            holdout / "daily_valuation.parquet",
        ),
        "master": (clean / "security_master.parquet", full / "security_master.parquet", None),
        "benchmark": (
            clean / "benchmark_index.parquet",
            full / "benchmark_index.parquet",
            holdout / "benchmark_index.parquet",
        ),
        "financials": (
            clean / "financial_statements.parquet",
            full / "financial_statements.parquet",
            holdout / "financial_statements.parquet",
        ),
        "events": (features / "events.parquet", None),
        "config": (cfg.path or Path("config/main.yaml"), None),
    }
    key = tuple(
        (name, _mtime(path))
        for name, pair in paths.items()
        for path in pair
        if path is not None
    )
    if _DATA_CACHE is not None and _DATA_CACHE[0] == key:
        return _DATA_CACHE[1]

    candidate_path = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    universe_path = candidate_path if candidate_path.is_file() else cfg.resolve_path("data.universe_file")
    universe = pd.read_csv(
        universe_path,
        dtype={"stock_id": "string", "selected_as_of": "string"},
    )
    if "group" not in universe.columns:
        universe["group"] = universe.get("status", "current").map(
            {"current": "current", "delisted": "delisted"}
        ).fillna("current")
    for column in ("selection_reason", "selected_as_of"):
        if column not in universe.columns:
            universe[column] = None
    prices = _combined(
        pd.read_parquet(paths["prices"][0]),
        paths["prices"][1],
        ["stock_id", "date"],
        paths["prices"][2],
    )
    revenue = _combined(
        pd.read_parquet(paths["revenue"][0]),
        paths["revenue"][1],
        ["stock_id", "revenue_month"],
        paths["revenue"][2],
    )
    flows = _combined(
        pd.read_parquet(paths["flows"][0]),
        paths["flows"][1],
        ["stock_id", "date"],
        paths["flows"][2],
    )
    valuation = _combined(
        pd.read_parquet(paths["valuation"][0]),
        paths["valuation"][1],
        ["stock_id", "date"],
        paths["valuation"][2],
    )
    master = _combined(
        pd.read_parquet(paths["master"][0]),
        paths["master"][1],
        ["stock_id"],
        paths["master"][2],
    )
    benchmark = _combined(
        pd.read_parquet(paths["benchmark"][0]),
        paths["benchmark"][1],
        ["date"],
        paths["benchmark"][2],
    )
    financials = _combined(
        pd.read_parquet(paths["financials"][0]) if paths["financials"][0].is_file() else pd.DataFrame(),
        paths["financials"][1],
        ["stock_id", "date", "statement", "type"],
        paths["financials"][2],
    )
    validate_table(prices, DAILY_PRICES)
    validate_table(revenue, MONTHLY_REVENUE)
    validate_table(flows, INSTITUTIONAL_FLOWS)
    validate_table(valuation, DAILY_VALUATION)
    if not financials.empty:
        validate_table(financials, FINANCIAL_STATEMENTS)
    events = pd.read_parquet(paths["events"][0]) if paths["events"][0].is_file() else pd.DataFrame()
    data = {
        "cfg": cfg,
        "universe": universe,
        "prices": prices,
        "revenue": revenue,
        "flows": flows,
        "valuation": valuation,
        "master": master,
        "events": events,
        "benchmark": benchmark,
        "financials": financials,
    }
    _DATA_CACHE = (key, data)
    return data


@lru_cache(maxsize=8)
def _q5_months(version: str) -> set[tuple[str, pd.Timestamp]]:
    path = versions.version_dir(_data()["cfg"], version, must_exist=True) / "tables" / "q5_contributions.csv"
    if not path.is_file():
        return set()
    frame = pd.read_csv(path, usecols=["stock_id", "revenue_month"], dtype={"stock_id": "string"})
    return {
        (str(row.stock_id), pd.Timestamp(row.revenue_month).normalize())
        for row in frame.itertuples(index=False)
    }


_STRATEGY_REGIME_CACHE: dict[str, dict[str, Any]] = {}


class StrategyUpdate(BaseModel):
    params: dict[str, float] | None = None
    status: str | None = None
    enabled: bool | None = None
    tags: list[str] | None = None
    notes: str | None = None


@router.get("/api/indicators/catalog")
def indicator_catalog() -> dict[str, Any]:
    """列出個股技術分析目前可用的指標與預設參數。"""
    cfg = _data()["cfg"]
    windows = [int(value) for value in cfg.get("indicators.sma_windows", [])]
    boll = cfg.get("indicators.bollinger", {})
    ema_cfg = cfg.get("indicators.ema_clouds", {})
    kd_cfg = cfg.get("indicators.kd", {})
    macd_cfg = cfg.get("indicators.macd", {})
    pivots = cfg.get("indicators.pivots", {})
    items = [
        {
            "key": "sma",
            "label": "SMA 簡單移動平均",
            "type": "overlay",
            "params": {"windows": windows},
            "description": "收盤價的 N 日簡單移動平均，用於觀察趨勢方向與均線位置。",
            "usage": "價格主圖；可同時顯示多組週期。",
        },
        {
            "key": "bollinger",
            "label": "布林通道",
            "type": "overlay",
            "params": {"window": int(boll.get("window", 20)), "std": float(boll.get("std", 2))},
            "description": "以移動平均與標準差構成上下軌，描述價格波動區間。",
            "usage": "價格主圖；可切換顯示。",
        },
        {
            "key": "ema_clouds",
            "label": "Ripster EMA Clouds",
            "type": "overlay",
            "params": {
                "pairs": ema_cfg.get(
                    "pairs", [[8, 9], [5, 12], [34, 50]]
                ),
                "source": ema_cfg.get("source", "hl2"),
                "ma_type": ema_cfg.get("ma_type", "ema"),
                "offset": ema_cfg.get("offset", 0),
            },
            "description": "以多組短／長 EMA 構成多層雲帶（預設 3 組，最多 5 組）；短在長之上為多頭雲，反之為空頭雲。",
            "usage": "價格主圖；可搭配均線或布林切換。",
        },
        {
            "key": "kd",
            "label": "KD 隨機指標",
            "type": "oscillator",
            "params": {
                "window": int(kd_cfg.get("window", 9)),
                "k_smooth": int(kd_cfg.get("k_smooth", 3)),
                "d_smooth": int(kd_cfg.get("d_smooth", 3)),
            },
            "description": "以區間高低點計算 K、D 曲線，描述短中期動能位置。",
            "usage": "技術分析副圖；與 RSI／MACD 擇一顯示。",
        },
        {
            "key": "rsi",
            "label": "RSI 相對強弱指標",
            "type": "oscillator",
            "params": {"window": int(cfg.get("indicators.rsi_window", 14))},
            "description": "Wilder 平滑的上漲／下跌動能比率，範圍 0–100。",
            "usage": "技術分析副圖；與 KD／MACD 擇一顯示。",
        },
        {
            "key": "macd",
            "label": "MACD",
            "type": "oscillator",
            "params": {
                "fast": int(macd_cfg.get("fast", 12)),
                "slow": int(macd_cfg.get("slow", 26)),
                "signal": int(macd_cfg.get("signal", 9)),
            },
            "description": "快慢 EMA 差與訊號線，描述趨勢動能與交叉。",
            "usage": "技術分析副圖；與 KD／RSI 擇一顯示。",
        },
        {
            "key": "volume_ma",
            "label": "成交量均線",
            "type": "volume",
            "params": {"window": int(cfg.get("indicators.volume_ma_window", 20))},
            "description": "成交量的 N 日均線，用於比較當前成交量與近期水準。",
            "usage": "成交量副圖。",
        },
        {
            "key": "pivots",
            "label": "高低價（波段高低點）",
            "type": "markers",
            "params": {
                "left": int(pivots.get("left", 5)),
                "right": int(pivots.get("right", 5)),
            },
            "description": "以左右 N 根 K 線偵測局部高點與低點，標記價格位置。",
            "usage": "價格主圖；可用「高低價」按鈕開關，參數可調。",
        },
    ]
    return {"items": items}


@router.get("/api/strategies")
def strategies() -> dict[str, Any]:
    """策略庫清單與管理狀態。"""
    return {"items": [strategy_detail(spec.key) for spec in strategy_specs()]}


@router.get("/api/strategies/{key}")
def strategy_item(key: str) -> dict[str, Any]:
    if key not in {spec.key for spec in strategy_specs()}:
        raise HTTPException(status_code=404, detail="未知策略")
    return strategy_detail(key)


@router.post("/api/strategies/{key}")
def strategy_update(key: str, payload: StrategyUpdate) -> dict[str, Any]:
    """更新策略參數、狀態、標籤與備註；寫入本機 override。"""
    try:
        save_strategy_override(
            key,
            params=payload.params,
            status=payload.status,
            enabled=payload.enabled,
            tags=payload.tags,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _STRATEGY_REGIME_CACHE.pop(key, None)
    return strategy_detail(key)


@router.post("/api/strategies/{key}/reset")
def strategy_reset(key: str) -> dict[str, Any]:
    """移除本機 override，回到預設。"""
    if key not in {spec.key for spec in strategy_specs()}:
        raise HTTPException(status_code=404, detail="未知策略")
    reset_strategy_override(key)
    _STRATEGY_REGIME_CACHE.pop(key, None)
    return strategy_detail(key)


@router.get("/api/strategies/{key}/regimes")
def strategy_regimes(key: str) -> dict[str, Any]:
    """策略在 pilot 宇宙的 regime 績效與 A–E 分級。"""
    if key not in {spec.key for spec in strategy_specs()}:
        raise HTTPException(status_code=404, detail="未知策略")
    if key not in _STRATEGY_REGIME_CACHE:
        data = _data()
        _STRATEGY_REGIME_CACHE[key] = strategy_regime_table(
            data["cfg"],
            key,
            data["prices"],
            data["universe"],
            data["benchmark"],
        )
    return _STRATEGY_REGIME_CACHE[key]


@router.get("/api/stocks/{code}/signals")
def stock_signals(code: str, strategy: str = "sma_cross") -> dict[str, Any]:
    """單檔策略訊號；只回傳進出場日期與統計，不回傳單檔績效。"""
    stock = _require_code(code)
    spec = next((item for item in strategy_specs() if item.key == strategy), None)
    if spec is None:
        raise HTTPException(status_code=404, detail="未知策略")
    if not spec.enabled:
        raise HTTPException(status_code=409, detail="此策略已停用")
    data = _data()
    prices = data["prices"].loc[data["prices"]["stock_id"].astype(str) == stock].copy()
    if prices.empty:
        raise HTTPException(status_code=404, detail="沒有行情資料")
    signals = generate_signals(prices, strategy)
    entries = signals.loc[signals["signal"] > 0, "date"]
    exits = signals.loc[signals["signal"] < 0, "date"]
    positions = signals["target"].to_numpy()
    holding_days: list[int] = []
    entry_index: int | None = None
    for index, value in enumerate(positions):
        if value == 1 and entry_index is None:
            entry_index = index
        elif value == 0 and entry_index is not None:
            holding_days.append(index - entry_index)
            entry_index = None
    if entry_index is not None:
        holding_days.append(len(positions) - entry_index)
    return {
        "stock_id": stock,
        "strategy": strategy,
        "entries": [pd.Timestamp(value).strftime("%Y-%m-%d") for value in entries],
        "exits": [pd.Timestamp(value).strftime("%Y-%m-%d") for value in exits],
        "stats": {
            "n_entries": int(len(entries)),
            "n_exits": int(len(exits)),
            "avg_holding_days": float(np.mean(holding_days)) if holding_days else None,
            "latest_position": int(positions[-1]) if len(positions) else 0,
        },
        "note": "只顯示策略訊號與描述性統計；個股頁不提供單檔績效（規則 10）。",
    }


def _resolve_version(version: str | None) -> str:
    cfg = _data()["cfg"]
    target = version or versions.default_version(cfg)
    if not versions.is_frozen(cfg, target):
        raise HTTPException(status_code=404, detail=f"版本 {target} 不存在或尚未凍結")
    return target


def _require_code(code: str) -> str:
    value = code.strip()
    if not _CODE_RE.fullmatch(value):
        raise HTTPException(status_code=400, detail="股票代號格式錯誤")
    universe = _data()["universe"]
    if value not in set(universe["stock_id"].astype(str)):
        raise HTTPException(status_code=404, detail="股票不在候選清單")
    return value


def _iso(value: Any) -> str | None:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return None
    stamp = pd.Timestamp(value)
    return None if pd.isna(stamp) else stamp.strftime("%Y-%m-%d")


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    clean = frame.replace({np.nan: None})
    for column in clean.columns:
        if pd.api.types.is_datetime64_any_dtype(clean[column]):
            clean[column] = clean[column].dt.strftime("%Y-%m-%d")
    return json.loads(clean.to_json(orient="records", force_ascii=False))


@router.get("/api/stocks/search")
def search(q: str = "", limit: int = 10) -> dict[str, Any]:
    """Pilot 宇宙內的模糊搜尋；limit 上限 20。"""
    universe = _data()["universe"].copy()
    universe["label"] = (
        universe["stock_id"].astype(str)
        + " "
        + universe["name"].fillna("").astype(str)
        + " "
        + universe["industry"].fillna("").astype(str)
    )
    query = q.strip()
    if not query:
        subset = universe.head(max(1, min(limit, 20)))
        score = [100.0] * len(subset)
    else:
        matches = process.extract(
            query,
            universe["label"].tolist(),
            scorer=fuzz.WRatio,
            limit=max(1, min(limit, 20)),
        )
        indices = [int(index) for _, _, index in matches]
        subset = universe.iloc[indices]
        score = [float(value) for _, value, _ in matches]
    items = []
    for (_, row), value in zip(subset.iterrows(), score, strict=True):
        items.append(
            {
                "stock_id": str(row["stock_id"]),
                "name": row.get("name"),
                "industry": row.get("industry"),
                "group": row.get("group"),
                "in_universe": True,
                "score": round(value, 1),
            }
        )
    return {"items": items, "count": len(items)}


@router.get("/api/market")
def market() -> dict[str, Any]:
    """側欄市場摘要：TAIEX 報酬指數最後兩日。"""
    benchmark = _data()["benchmark"]
    if benchmark.empty:
        return {"items": []}
    frame = benchmark.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date").tail(2)
    if frame.empty:
        return {"items": []}
    last = frame.iloc[-1]
    prev = frame.iloc[-2] if len(frame) > 1 else None
    change = float(last["close"]) - float(prev["close"]) if prev is not None else None
    change_pct = (
        change / float(prev["close"]) if prev is not None and float(prev["close"]) else None
    )
    return {
        "items": [
            {
                "label": "TAIEX 報酬指數",
                "last": float(last["close"]),
                "change": change,
                "change_pct": change_pct,
                "date": _iso(last["date"]),
            }
        ]
    }


@router.get("/api/stocks/quotes")
def quotes(codes: str) -> dict[str, Any]:
    """批次自選股報價；最多 20 檔，只回傳最後兩日漲跌。"""
    requested = [value.strip() for value in codes.split(",") if value.strip()]
    unique = list(dict.fromkeys(requested))[:20]
    data = _data()
    universe = data["universe"]
    names = dict(
        zip(
            universe["stock_id"].astype(str),
            universe["name"].astype(str),
            strict=True,
        )
    )
    prices = data["prices"]
    items: list[dict[str, Any]] = []
    for code in unique:
        if code not in names:
            continue
        subset = prices.loc[prices["stock_id"].astype(str) == code].sort_values("date").tail(2)
        if subset.empty:
            continue
        last = subset.iloc[-1]
        prev = subset.iloc[-2] if len(subset) > 1 else None
        change = float(last["close_adj"]) - float(prev["close_adj"]) if prev is not None else None
        change_pct = (
            change / float(prev["close_adj"]) if prev is not None and float(prev["close_adj"]) else None
        )
        items.append(
            {
                "stock_id": code,
                "name": names[code],
                "last": float(last["close_adj"]),
                "change": change,
                "change_pct": change_pct,
                "date": _iso(last["date"]),
            }
        )
    return {"items": items, "count": len(items)}


@router.get("/api/stocks/{code}/context")
def context(code: str, version: str | None = None) -> dict[str, Any]:
    """個股相對大盤、月／季／年線與 52 週高低點的描述性脈絡。"""
    _resolve_version(version)
    stock = _require_code(code)
    data = _data()
    prices = data["prices"].loc[data["prices"]["stock_id"].astype(str) == stock].copy()
    if prices.empty:
        raise HTTPException(status_code=404, detail="沒有行情資料")
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices.sort_values("date").set_index("date")
    close = prices["close_adj"].astype(float)

    ma_items = []
    for window, label in ((20, "月線 20D"), (60, "季線 60D"), (240, "年線 240D")):
        average = close.rolling(window, min_periods=window).mean().iloc[-1] if len(close) >= window else np.nan
        distance = float(close.iloc[-1] / average - 1.0) if np.isfinite(average) and average else None
        ma_items.append(
            {
                "window": window,
                "label": label,
                "value": float(average) if np.isfinite(average) else None,
                "distance": distance,
                "above": bool(distance is not None and distance >= 0),
            }
        )

    trailing = close.tail(252)
    high = float(trailing.max())
    low = float(trailing.min())
    high_date = _iso(trailing.idxmax())
    low_date = _iso(trailing.idxmin())
    latest = float(close.iloc[-1])

    benchmark = data["benchmark"]
    relative: list[dict[str, Any]] = []
    if not benchmark.empty:
        bench = benchmark.copy()
        bench["date"] = pd.to_datetime(bench["date"])
        bench = bench.sort_values("date").set_index("date")["close"].astype(float)
        joined = pd.concat([close.rename("stock"), bench.rename("benchmark")], axis=1).dropna()
        for days, label in ((21, "1M"), (63, "3M"), (126, "6M"), (252, "1Y")):
            if len(joined) <= days:
                continue
            stock_return = float(joined["stock"].iloc[-1] / joined["stock"].iloc[-1 - days] - 1)
            bench_return = float(
                joined["benchmark"].iloc[-1] / joined["benchmark"].iloc[-1 - days] - 1
            )
            relative.append(
                {
                    "period": label,
                    "stock_return": stock_return,
                    "benchmark_return": bench_return,
                    "excess": stock_return - bench_return,
                }
            )
    return {
        "stock_id": stock,
        "as_of": _iso(close.index[-1]),
        "close": latest,
        "above_moving_averages": ma_items,
        "range_52w": {
            "high": high,
            "high_date": high_date,
            "low": low,
            "low_date": low_date,
            "position": (latest - low) / (high - low) if high > low else None,
            "new_high": bool(latest >= high * 0.999),
            "new_low": bool(latest <= low * 1.001),
        },
        "relative_to_taiex": relative,
    }


@lru_cache(maxsize=1)
def _official_profile_frame() -> pd.DataFrame:
    """TWSE 官方公司基本資料（成立日／上市日）；缺失時回傳空表。"""
    from src.ingest.official_profile import load_profile

    return load_profile()


def _official_profile_row(stock: str) -> dict[str, Any]:
    frame = _official_profile_frame()
    if frame.empty:
        return {}
    rows = frame.loc[frame["stock_id"].astype(str) == stock]
    return {} if rows.empty else rows.iloc[0].to_dict()


@router.get("/api/stocks/{code}/profile")
def profile(code: str, version: str | None = None) -> dict[str, Any]:
    """個股基本資料與研究脈絡；不含單檔績效。"""
    resolved = _resolve_version(version)
    stock = _require_code(code)
    data = _data()
    universe = data["universe"]
    row = universe.loc[universe["stock_id"].astype(str) == stock].iloc[0]
    stats_path = versions.version_dir(data["cfg"], resolved) / "tables" / "universe_stats.csv"
    stats = pd.read_csv(stats_path, dtype={"stock_id": "string"})
    stat = stats.loc[stats["stock_id"].astype(str) == stock]
    master = data["master"].loc[data["master"]["stock_id"].astype(str) == stock]
    prices = data["prices"].loc[data["prices"]["stock_id"].astype(str) == stock]
    revenue = data["revenue"].loc[data["revenue"]["stock_id"].astype(str) == stock]
    flows = data["flows"].loc[data["flows"]["stock_id"].astype(str) == stock]
    official = _official_profile_row(stock)
    q5_months = sum(
        1 for stock_id, _ in _q5_months(resolved) if stock_id == stock
    )
    return {
        "stock_id": stock,
        "name": row.get("name"),
        "industry": row.get("industry"),
        "market": row.get("market"),
        "group": row.get("group"),
        "selection_reason": row.get("selection_reason") if pd.notna(row.get("selection_reason")) else None,
        "selected_as_of": _iso(row.get("selected_as_of")) if pd.notna(row.get("selected_as_of")) else None,
        "founded_date": official.get("founded_date") if pd.notna(official.get("founded_date")) else None,
        "official_listing_date": official.get("listing_date") if pd.notna(official.get("listing_date")) else None,
        "listing_date": _iso(master["listing_date"].iloc[0]) if len(master) else None,
        "listing_date_note": "行情資料起日（近似），非掛牌日",
        "delisting_date": _iso(master["delisting_date"].iloc[0])
        if len(master) and pd.notna(master["delisting_date"].iloc[0])
        else None,
        "coverage": {
            "price_start": _iso(prices["date"].min()),
            "price_end": _iso(prices["date"].max()),
            "price_days": int(len(prices)),
            "revenue_months": int(len(revenue)),
            "flow_days": int(len(flows)),
        },
        "research": {
            "version": resolved,
            "q5_months": int(stat["q5_months"].iloc[0]) if len(stat) else q5_months,
            "avg_surp": float(stat["avg_surp"].iloc[0]) if len(stat) else None,
            "q5_contribution": float(stat["q5_contribution"].iloc[0]) if len(stat) else None,
        },
        "disclaimer": "本頁為單一個股的描述性資訊，不構成策略績效或投資建議。",
    }


@router.get("/api/stocks/{code}/ohlcv")
def ohlcv(
    code: str,
    adjusted: bool = True,
    freq: str = "D",
    start: str | None = None,
    end: str | None = None,
    limit: int = _MAX_ROWS,
) -> dict[str, Any]:
    """還原價 OHLCV；本地端時間範圍與筆數上限。"""
    stock = _require_code(code)
    if not adjusted:
        raise HTTPException(status_code=400, detail="目前只提供還原價序列")
    if freq not in {"D", "W", "M"}:
        raise HTTPException(status_code=400, detail="freq 只接受 D/W/M")
    data = _data()["prices"]
    frame = data.loc[data["stock_id"].astype(str) == stock].copy()
    frame["date"] = pd.to_datetime(frame["date"])
    if start:
        frame = frame.loc[frame["date"] >= pd.Timestamp(start)]
    if end:
        frame = frame.loc[frame["date"] <= pd.Timestamp(end)]
    frame = frame.sort_values("date")
    if freq != "D":
        frame = (
            frame.set_index("date")
            .resample("W-FRI" if freq == "W" else "ME")
            .agg(
                {
                    "open_adj": "first",
                    "high_adj": "max",
                    "low_adj": "min",
                    "close_adj": "last",
                    "volume_shares": "sum",
                    "turnover_twd": "sum",
                }
            )
            .dropna(subset=["open_adj", "close_adj"])
            .reset_index()
        )
    limit = max(1, min(int(limit), _MAX_ROWS))
    frame = frame.tail(limit)
    frame = frame.rename(
        columns={
            "open_adj": "open",
            "high_adj": "high",
            "low_adj": "low",
            "close_adj": "close",
            "volume_shares": "volume",
            "turnover_twd": "turnover",
        }
    )
    return {
        "stock_id": stock,
        "adjusted": True,
        "freq": freq,
        "rows": _records(
            frame.loc[:, ["date", "open", "high", "low", "close", "volume", "turnover"]]
        ),
    }


@router.get("/api/stocks/{code}/indicators")
def indicators(
    code: str,
    names: str | None = None,
    start: str | None = None,
    end: str | None = None,
    limit: int = _MAX_ROWS,
    sma_windows: str | None = None,
    boll_window: int | None = None,
    boll_std: float | None = None,
    ema_pairs: str | None = None,
    ema_source: str | None = None,
    ema_type: str | None = None,
    ema_offset: int | None = None,
    kd_window: int | None = None,
    kd_k: int | None = None,
    kd_d: int | None = None,
    rsi_window: int | None = None,
    macd_fast: int | None = None,
    macd_slow: int | None = None,
    macd_signal: int | None = None,
    volume_ma: int | None = None,
) -> dict[str, Any]:
    """技術指標；只使用當期與過去資料。

    Query 參數可覆寫 `config/main.yaml` 的預設值；所有值都有範圍驗證。
    """
    stock = _require_code(code)
    data = _data()
    cfg = data["cfg"].with_overrides(
        _indicator_overrides(
            data["cfg"],
            sma_windows=sma_windows,
            boll_window=boll_window,
            boll_std=boll_std,
            ema_pairs=ema_pairs,
            ema_source=ema_source,
            ema_type=ema_type,
            ema_offset=ema_offset,
            kd_window=kd_window,
            kd_k=kd_k,
            kd_d=kd_d,
            rsi_window=rsi_window,
            macd_fast=macd_fast,
            macd_slow=macd_slow,
            macd_signal=macd_signal,
            volume_ma=volume_ma,
        )
    )
    prices = data["prices"].loc[data["prices"]["stock_id"].astype(str) == stock].copy()
    prices["date"] = pd.to_datetime(prices["date"])
    frame = indicator_frame(prices, cfg, set(names.split(",")) if names else None)
    if start:
        frame = frame.loc[frame["date"] >= pd.Timestamp(start)]
    if end:
        frame = frame.loc[frame["date"] <= pd.Timestamp(end)]
    limit = max(1, min(int(limit), _MAX_ROWS))
    frame = frame.tail(limit)
    return {"stock_id": stock, "rows": _records(frame), "params": _indicator_params(cfg)}


def _indicator_overrides(
    cfg: Any,
    *,
    sma_windows: str | None,
    boll_window: int | None,
    boll_std: float | None,
    ema_pairs: str | None,
    ema_source: str | None,
    ema_type: str | None,
    ema_offset: int | None,
    kd_window: int | None,
    kd_k: int | None,
    kd_d: int | None,
    rsi_window: int | None,
    macd_fast: int | None,
    macd_slow: int | None,
    macd_signal: int | None,
    volume_ma: int | None,
) -> dict[str, Any]:
    """驗證並轉成 Config override；錯誤回 400。"""
    overrides: dict[str, Any] = {}
    if sma_windows is not None:
        try:
            windows = sorted({int(value.strip()) for value in sma_windows.split(",") if value.strip()})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="sma_windows 格式錯誤") from exc
        if not windows or len(windows) > 5 or any(window < 2 or window > 500 for window in windows):
            raise HTTPException(
                status_code=400,
                detail="sma_windows 需 1–5 個、每個介於 2–500",
            )
        overrides["indicators.sma_windows"] = windows
    if boll_window is not None:
        _check_range("boll_window", boll_window, 2, 250)
        overrides["indicators.bollinger.window"] = int(boll_window)
    if boll_std is not None:
        _check_range("boll_std", boll_std, 0.5, 5.0)
        overrides["indicators.bollinger.std"] = float(boll_std)
    if ema_pairs is not None:
        pairs: list[list[int]] = []
        for item in ema_pairs.split(","):
            text = item.strip()
            if not text:
                continue
            parts = text.replace("x", ":").split(":")
            if len(parts) != 2:
                raise HTTPException(status_code=400, detail="ema_pairs 格式需為 short:long")
            try:
                short, long = int(parts[0]), int(parts[1])
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="ema_pairs 需為整數") from exc
            if short < 2 or long > 500 or short >= long:
                raise HTTPException(
                    status_code=400,
                    detail="ema_pairs 每個週期需 2–500，且 short < long",
                )
            pairs.append([short, long])
        if not 1 <= len(pairs) <= 5:
            raise HTTPException(status_code=400, detail="ema_pairs 需 1–5 組")
        overrides["indicators.ema_clouds.pairs"] = pairs
    if ema_source is not None:
        if ema_source not in {"hl2", "close"}:
            raise HTTPException(status_code=400, detail="ema_source 必須是 hl2 或 close")
        overrides["indicators.ema_clouds.source"] = ema_source
    if ema_type is not None:
        if ema_type not in {"ema", "sma"}:
            raise HTTPException(status_code=400, detail="ema_type 必須是 ema 或 sma")
        overrides["indicators.ema_clouds.ma_type"] = ema_type
    if ema_offset is not None:
        _check_range("ema_offset", ema_offset, 0, 50)
        overrides["indicators.ema_clouds.offset"] = int(ema_offset)
    if kd_window is not None:
        _check_range("kd_window", kd_window, 2, 120)
        overrides["indicators.kd.window"] = int(kd_window)
    if kd_k is not None:
        _check_range("kd_k", kd_k, 1, 20)
        overrides["indicators.kd.k_smooth"] = int(kd_k)
    if kd_d is not None:
        _check_range("kd_d", kd_d, 1, 20)
        overrides["indicators.kd.d_smooth"] = int(kd_d)
    if rsi_window is not None:
        _check_range("rsi_window", rsi_window, 2, 120)
        overrides["indicators.rsi_window"] = int(rsi_window)
    if macd_fast is not None:
        _check_range("macd_fast", macd_fast, 2, 100)
        overrides["indicators.macd.fast"] = int(macd_fast)
    if macd_slow is not None:
        _check_range("macd_slow", macd_slow, 3, 250)
        overrides["indicators.macd.slow"] = int(macd_slow)
    if macd_signal is not None:
        _check_range("macd_signal", macd_signal, 2, 100)
        overrides["indicators.macd.signal"] = int(macd_signal)
    if volume_ma is not None:
        _check_range("volume_ma", volume_ma, 2, 250)
        overrides["indicators.volume_ma_window"] = int(volume_ma)
    fast = overrides.get("indicators.macd.fast", cfg.get("indicators.macd.fast", 12))
    slow = overrides.get("indicators.macd.slow", cfg.get("indicators.macd.slow", 26))
    if int(fast) >= int(slow):
        raise HTTPException(status_code=400, detail="MACD fast 必須小於 slow")
    return overrides


def _check_range(name: str, value: float, lower: float, upper: float) -> None:
    if not lower <= float(value) <= upper:
        raise HTTPException(status_code=400, detail=f"{name} 需介於 {lower}–{upper}")


def _indicator_params(cfg: Any) -> dict[str, Any]:
    """回傳本次使用的指標參數，供前端顯示。"""
    return {
        "sma_windows": [int(value) for value in cfg.get("indicators.sma_windows", [])],
        "bollinger": {
            "window": int(cfg.get("indicators.bollinger.window", 20)),
            "std": float(cfg.get("indicators.bollinger.std", 2)),
        },
        "ema_clouds": {
            "pairs": [
                [int(pair[0]), int(pair[1])]
                for pair in cfg.get(
                    "indicators.ema_clouds.pairs",
                    [[8, 9], [5, 12], [34, 50]],
                )
            ],
            "source": str(cfg.get("indicators.ema_clouds.source", "hl2")),
            "ma_type": str(cfg.get("indicators.ema_clouds.ma_type", "ema")),
            "offset": int(cfg.get("indicators.ema_clouds.offset", 0)),
        },
        "kd": {
            "window": int(cfg.get("indicators.kd.window", 9)),
            "k_smooth": int(cfg.get("indicators.kd.k_smooth", 3)),
            "d_smooth": int(cfg.get("indicators.kd.d_smooth", 3)),
        },
        "rsi_window": int(cfg.get("indicators.rsi_window", 14)),
        "macd": {
            "fast": int(cfg.get("indicators.macd.fast", 12)),
            "slow": int(cfg.get("indicators.macd.slow", 26)),
            "signal": int(cfg.get("indicators.macd.signal", 9)),
        },
        "volume_ma_window": int(cfg.get("indicators.volume_ma_window", 20)),
    }


@router.get("/api/stocks/{code}/pivots")
def pivots(
    code: str,
    left: int | None = None,
    right: int | None = None,
    limit: int = 300,
) -> dict[str, Any]:
    """波段高低點；left/right 為左右 K 線數，預設讀 config。"""
    stock = _require_code(code)
    data = _data()
    left_value = int(left if left is not None else data["cfg"].get("indicators.pivots.left", 5))
    right_value = int(right if right is not None else data["cfg"].get("indicators.pivots.right", 5))
    if not 1 <= left_value <= 50 or not 1 <= right_value <= 50:
        raise HTTPException(status_code=400, detail="pivot left/right 需介於 1–50")
    prices = data["prices"].loc[data["prices"]["stock_id"].astype(str) == stock].copy()
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices.sort_values("date")
    frame = pivot_points(
        prices["high_adj"],
        prices["low_adj"],
        prices["date"].reset_index(drop=True),
        left=left_value,
        right=right_value,
    )
    frame = frame.tail(max(1, min(int(limit), 1000)))
    return {
        "stock_id": stock,
        "left": left_value,
        "right": right_value,
        "rows": _records(frame),
    }


@router.get("/api/stocks/{code}/events")
def events(
    code: str,
    version: str | None = None,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any]:
    """營收、Q5 入選、漲跌停、爆量與下市事件。"""
    resolved = _resolve_version(version)
    stock = _require_code(code)
    data = _data()
    items: list[dict[str, Any]] = []
    events_frame = data["events"]
    if not events_frame.empty:
        subset = events_frame.loc[events_frame["stock_id"].astype(str) == stock].copy()
        selected = {
            month for stock_id, month in _q5_months(resolved) if stock_id == stock
        }
        for row in subset.itertuples(index=False):
            month = pd.Timestamp(row.revenue_month).normalize()
            items.append(
                {
                    "date": _iso(row.entry_date),
                    "type": "revenue",
                    "label": "月營收（保守估計日）",
                    "revenue_month": month.strftime("%Y-%m-%d"),
                    "revenue": float(row.revenue) if pd.notna(row.revenue) else None,
                    "yoy": float(row.yoy) if pd.notna(row.yoy) else None,
                    "surp": float(row.surp) if pd.notna(row.surp) else None,
                    "q5": month in selected,
                }
            )
    prices = data["prices"].loc[data["prices"]["stock_id"].astype(str) == stock].copy()
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices.sort_values("date")
    prices["volume_ma60"] = prices["volume_shares"].rolling(60, min_periods=60).mean()
    for row in prices.itertuples(index=False):
        if bool(row.open_limit_up):
            items.append({"date": _iso(row.date), "type": "limit_up", "label": "開盤漲停"})
        if bool(row.open_limit_down):
            items.append({"date": _iso(row.date), "type": "limit_down", "label": "開盤跌停"})
        if pd.notna(row.volume_ma60) and row.volume_shares >= row.volume_ma60 * 3.0:
            items.append(
                {
                    "date": _iso(row.date),
                    "type": "volume_spike",
                    "label": "成交量 ≥ 60 日均量 3 倍",
                }
            )
    master = data["master"].loc[data["master"]["stock_id"].astype(str) == stock]
    if len(master) and pd.notna(master["delisting_date"].iloc[0]):
        items.append(
            {
                "date": _iso(master["delisting_date"].iloc[0]),
                "type": "delisting",
                "label": "下市日（近似）",
            }
        )
    if start:
        items = [item for item in items if item["date"] and item["date"] >= start]
    if end:
        items = [item for item in items if item["date"] and item["date"] <= end]
    items.sort(key=lambda item: item["date"] or "")
    return {"stock_id": stock, "version": resolved, "items": items}


@router.get("/api/stocks/{code}/fundamentals")
def fundamentals(
    code: str,
    version: str | None = None,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any]:
    """月營收、SURP、PBR/PER；季度 EPS／毛利率暫不提供。"""
    resolved = _resolve_version(version)
    stock = _require_code(code)
    data = _data()
    revenue = data["revenue"].loc[data["revenue"]["stock_id"].astype(str) == stock].copy()
    revenue["revenue_month"] = pd.to_datetime(revenue["revenue_month"])
    events = data["events"]
    if not events.empty:
        subset = events.loc[events["stock_id"].astype(str) == stock, ["revenue_month", "yoy", "surp"]]
        subset["revenue_month"] = pd.to_datetime(subset["revenue_month"])
        revenue = revenue.merge(subset, on="revenue_month", how="left")
    valuation = data["valuation"].loc[data["valuation"]["stock_id"].astype(str) == stock].copy()
    valuation["date"] = pd.to_datetime(valuation["date"])
    if start:
        revenue = revenue.loc[revenue["revenue_month"] >= pd.Timestamp(start)]
        valuation = valuation.loc[valuation["date"] >= pd.Timestamp(start)]
    if end:
        revenue = revenue.loc[revenue["revenue_month"] <= pd.Timestamp(end)]
        valuation = valuation.loc[valuation["date"] <= pd.Timestamp(end)]
    valuation = valuation.sort_values("date").copy()
    valuation["dividend_yield"] = valuation["dividend_yield"] / 100.0
    return {
        "stock_id": stock,
        "version": resolved,
        "revenue": _records(
            revenue.sort_values("revenue_month").loc[:, ["revenue_month", "revenue", "yoy", "surp"]]
        ),
        "valuation": _records(
            valuation.loc[:, ["date", "pbr", "per", "dividend_yield"]]
        ),
        "note": "季度 EPS／毛利率需可驗證公告日，暫不提供。",
    }


@router.get("/api/stocks/{code}/financials")
def financials(code: str, version: str | None = None) -> dict[str, Any]:
    """財務分析：估值、會計比率、DuPont、風險特徵；不含單檔績效。"""
    resolved = _resolve_version(version)
    stock = _require_code(code)
    data = _data()
    if data["financials"].empty:
        raise HTTPException(
            status_code=404,
            detail="尚未抓取財務報表；請執行 uv run python -m src.ingest.financials",
        )
    return {
        **financial_analysis(
            data["financials"],
            data["valuation"],
            data["prices"],
            data["benchmark"],
            stock,
        ),
        "version": resolved,
    }


@router.get("/stocks/{code}", response_class=HTMLResponse)
def stock_page(code: str, version: str | None = None, embed: bool = False) -> HTMLResponse:
    """個股頁 HTML shell；資料由同源 API 載入。"""
    stock = _require_code(code)
    resolved = _resolve_version(version)
    row = _data()["universe"].loc[_data()["universe"]["stock_id"].astype(str) == stock].iloc[0]
    title = f"{stock} {row.get('name', '')}"
    body = f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="color-scheme" content="dark" />
  <title>{_escape(title)} · 量化智研 Quant Intelligence</title>
  <link rel="stylesheet" href="/static/styles.css" />
  <link rel="stylesheet" href="/static/stock.css?v=20261210d" />
  <link rel="stylesheet" href="/static/vendor/katex/katex.min.css" />
</head>
<body class="{'embed' if embed else ''}" data-stock="{_escape(stock)}" data-version="{_escape(resolved)}">
  <button type="button" id="stock-sidebar-toggle" class="stock-sidebar-toggle"
          aria-label="開啟自選股側欄" aria-expanded="false">
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <rect x="4" y="4" width="16" height="16" rx="3"/>
      <path d="M15 4v16"/><path d="M9 9h3"/><path d="M9 12h3"/>
    </svg>
  </button>
  <aside id="stock-sidebar" class="stock-sidebar" aria-hidden="true">
    <div class="stock-sidebar-head">
      <div>
        <span>ACCOUNT</span>
        <strong id="sidebar-account">—</strong>
      </div>
      <button type="button" id="sidebar-add" class="sidebar-plus" aria-label="加入自選股">＋</button>
    </div>
    <form id="sidebar-add-form" class="sidebar-add-form" hidden>
      <input id="sidebar-search" type="search" placeholder="搜尋代號或名稱" autocomplete="off" />
      <div id="sidebar-search-results" class="sidebar-search-results"></div>
    </form>
    <section class="stock-sidebar-section">
      <div class="stock-sidebar-title">自選股 <span id="watchlist-count">0</span></div>
      <div id="watchlist" class="watchlist"></div>
    </section>
    <section class="stock-sidebar-section">
      <div class="stock-sidebar-title">市場</div>
      <div id="sidebar-market" class="sidebar-market"></div>
    </section>
    <section class="stock-sidebar-section stock-sidebar-links">
      <div class="stock-sidebar-title">快速前往</div>
      <button type="button" data-stock-tab="technical">技術分析</button>
      <button type="button" data-stock-tab="basic">基本資料</button>
      <button type="button" data-stock-tab="financial">財務分析</button>
      <button type="button" data-stock-tab="recent">近期事件</button>
      <button type="button" data-stock-tab="research">研究脈絡</button>
    </section>
  </aside>
  <main class="stock-shell">
    <header class="stock-head">
      <a href="/#/universe" class="back-link">← 宇宙</a>
      <div class="stock-heading-inline">
        <h1>{_escape(title)}</h1>
        <p id="stock-meta" class="stock-meta">載入中…</p>
      </div>
    </header>
    <nav class="stock-tabs" aria-label="個股分頁">
      <button type="button" data-stock-tab="technical" class="active">技術分析</button>
      <button type="button" data-stock-tab="basic">基本資料</button>
      <button type="button" data-stock-tab="financial">財務分析</button>
      <button type="button" data-stock-tab="recent">近期事件</button>
      <button type="button" data-stock-tab="research">研究脈絡</button>
    </nav>
    <section id="stock-basic" class="stock-panel">
      <div id="stock-basic-cards" class="stock-cards"></div>
      <div class="stock-two-col">
        <div>
          <h2>月營收與 SURP（近 12 月）</h2>
          <div id="stock-revenue" class="stock-table"></div>
        </div>
        <div>
          <h2>估值（近 12 筆）</h2>
          <div id="stock-valuation" class="stock-table"></div>
        </div>
      </div>
      <p class="faint">季度 EPS／毛利率需可驗證公告日，暫不提供；財報比率另見財務分析。</p>
    </section>
    <section id="stock-technical" class="stock-panel active">
      <div class="stock-controls stock-indicator-bar">
        <span>指標</span>
        <button type="button" data-stock-overlay="sma" class="active">均線</button>
        <button type="button" data-stock-overlay="bollinger">布林</button>
        <button type="button" data-stock-overlay="ema_clouds">EMA 雲</button>
        <button type="button" data-stock-ema-lines>EMA 線</button>
        <button type="button" data-stock-pivot="on" class="active" title="顯示／隱藏波段高低價">高低價</button>
        <button type="button" data-stock-volume class="active">成交量</button>
        <button type="button" data-stock-osc="kd" class="active">KD</button>
        <button type="button" data-stock-osc="rsi">RSI</button>
        <button type="button" data-stock-osc="macd">MACD</button>
      </div>
      <div class="stock-chart-stage">
        <div id="stock-chart" class="stock-chart"></div>
        <div class="stock-chart-hud">
          <div class="stock-chart-hud-head">
            <div class="stock-chart-id">
              <strong id="stock-chart-symbol">—</strong>
              <span id="stock-chart-market"></span>
            </div>
            <div id="stock-chart-ohlc" class="stock-chart-ohlc"></div>
          </div>
          <div id="stock-legend" class="stock-legend"></div>
        </div>
      </div>
      <div class="stock-controls">
        <span>週期</span>
        <button type="button" data-stock-freq="D" class="active">日</button>
        <button type="button" data-stock-freq="W">週</button>
        <button type="button" data-stock-freq="M">月</button>
        <span id="stock-chart-note" class="faint"></span>
      </div>
      <div class="stock-controls">
        <span>策略</span>
        <select id="stock-strategy" class="stock-strategy-select">
          <option value="">不顯示策略訊號</option>
        </select>
        <span id="stock-signal-summary" class="faint"></span>
      </div>
      <p class="faint" style="margin:8px 2px 0;font-size:9px">
      技術分析合併本地最新資料（clean_full＋holdout）做描述性顯示；
      研究報告、風險模型與 Q5 仍只使用 2024-12-31 以前。
      2025–2026 為最終 holdout，本頁不用於模型或研究。</p>
      <button type="button" id="indicator-settings-open" class="indicator-settings-button">⚙ 指標設定</button>
      <div id="indicator-settings" class="indicator-modal" aria-hidden="true">
        <div class="indicator-modal-backdrop" data-close-settings></div>
        <div class="indicator-modal-panel" role="dialog" aria-modal="true" aria-labelledby="indicator-settings-title">
          <header class="indicator-modal-head">
            <div>
              <span>INDICATOR SETTINGS</span>
              <h3 id="indicator-settings-title">Settings</h3>
            </div>
            <button type="button" class="indicator-modal-close" id="indicator-settings-close"
              aria-label="關閉">✕</button>
          </header>
          <div class="indicator-modal-content">
          <div class="indicator-tabs" role="tablist" aria-label="指標分類">
            <button type="button" class="active" data-indicator-tab="sma" role="tab" aria-selected="true">均線</button>
            <button type="button" data-indicator-tab="bollinger" role="tab" aria-selected="false">布林</button>
            <button type="button" data-indicator-tab="ema_clouds" role="tab" aria-selected="false">EMA 雲</button>
            <button type="button" data-indicator-tab="kd" role="tab" aria-selected="false">KD</button>
            <button type="button" data-indicator-tab="rsi" role="tab" aria-selected="false">RSI</button>
            <button type="button" data-indicator-tab="macd" role="tab" aria-selected="false">MACD</button>
            <button type="button" data-indicator-tab="volume" role="tab" aria-selected="false">量</button>
            <button type="button" data-indicator-tab="pivots" role="tab" aria-selected="false">高低價</button>
          </div>
          <div class="indicator-modal-body">
            <section class="indicator-settings-group active" data-indicator-section="sma">
              <div class="indicator-settings-title">
                <strong>均線 SMA</strong><span>以還原收盤價計算</span>
              </div>
              <label>SMA 週期（逗號分隔）<input id="param-sma" type="text" value="5,20,60,120,240" /></label>
              <div class="indicator-colors">
                <label><span>SMA 1</span><input type="color" id="color-sma-1" value="#fbbf24" /></label>
                <label><span>SMA 2</span><input type="color" id="color-sma-2" value="#60a5fa" /></label>
                <label><span>SMA 3</span><input type="color" id="color-sma-3" value="#c084fc" /></label>
                <label><span>SMA 4</span><input type="color" id="color-sma-4" value="#34d399" /></label>
                <label><span>SMA 5</span><input type="color" id="color-sma-5" value="#f472b6" /></label>
              </div>
            </section>
            <section class="indicator-settings-group" data-indicator-section="bollinger">
              <div class="indicator-settings-title"><strong>布林通道</strong><span>Bollinger Bands</span></div>
              <div class="indicator-grid-2">
                <label>週期<input id="param-boll-window" type="number" min="2" max="250" value="20" /></label>
                <label>標準差倍數
                  <input id="param-boll-std" type="number" min="0.5" max="5" step="0.1" value="2" />
                </label>
              </div>
              <div class="indicator-colors">
                <label><span>上軌</span><input type="color" id="color-boll-upper" value="#94a3b8" /></label>
                <label><span>中軌</span><input type="color" id="color-boll-middle" value="#64748b" /></label>
                <label><span>下軌</span><input type="color" id="color-boll-lower" value="#94a3b8" /></label>
              </div>
            </section>
            <section class="indicator-settings-group" data-indicator-section="ema_clouds">
              <div class="indicator-settings-title">
                <strong>Ripster EMA Clouds</strong>
                <span>短／長 EMA 雲帶；空白代表不顯示該組</span>
              </div>
              <div class="ema-pair-list">
                <div class="ema-pair-row">
                  <span>Cloud 1</span>
                  <input id="param-ema-short-1" type="number" min="2" max="500" value="8" />
                  <i>／</i>
                  <input id="param-ema-long-1" type="number" min="2" max="500" value="9" />
                </div>
                <div class="ema-pair-row">
                  <span>Cloud 2</span>
                  <input id="param-ema-short-2" type="number" min="2" max="500" value="5" />
                  <i>／</i>
                  <input id="param-ema-long-2" type="number" min="2" max="500" value="12" />
                </div>
                <div class="ema-pair-row">
                  <span>Cloud 3</span>
                  <input id="param-ema-short-3" type="number" min="2" max="500" value="34" />
                  <i>／</i>
                  <input id="param-ema-long-3" type="number" min="2" max="500" value="50" />
                </div>
                <div class="ema-pair-row">
                  <span>Cloud 4</span>
                  <input id="param-ema-short-4" type="number" min="2" max="500" placeholder="72" />
                  <i>／</i>
                  <input id="param-ema-long-4" type="number" min="2" max="500" placeholder="89" />
                </div>
                <div class="ema-pair-row">
                  <span>Cloud 5</span>
                  <input id="param-ema-short-5" type="number" min="2" max="500" placeholder="180" />
                  <i>／</i>
                  <input id="param-ema-long-5" type="number" min="2" max="500" placeholder="200" />
                </div>
              </div>
              <div class="indicator-grid-2" style="margin-top:10px">
                <label>來源
                  <select id="param-ema-source">
                    <option value="hl2" selected>(H+L)/2</option>
                    <option value="close">Close</option>
                  </select>
                </label>
                <label>類型
                  <select id="param-ema-type">
                    <option value="ema" selected>EMA</option>
                    <option value="sma">SMA</option>
                  </select>
                </label>
                <label>Offset
                  <input id="param-ema-offset" type="number" min="0" max="50" value="0" />
                </label>
              </div>
              <label class="indicator-check">
                <input id="param-ema-lines" type="checkbox" />
                顯示 EMA 線（Pine 的 Show EMA Line）
              </label>
              <div class="indicator-colors">
                <label><span>多頭雲</span><input type="color" id="color-ema-up" value="#22c55e" /></label>
                <label><span>空頭雲</span><input type="color" id="color-ema-down" value="#be185d" /></label>
                <label><span>短線</span><input type="color" id="color-ema-short" value="#86efac" /></label>
                <label><span>長線</span><input type="color" id="color-ema-long" value="#166534" /></label>
              </div>
            </section>
            <section class="indicator-settings-group" data-indicator-section="kd">
              <div class="indicator-settings-title"><strong>KD 隨機指標</strong><span>9, 3, 3</span></div>
              <div class="indicator-grid-3">
                <label>週期<input id="param-kd-window" type="number" min="2" max="120" value="9" /></label>
                <label>K 平滑<input id="param-kd-k" type="number" min="1" max="20" value="3" /></label>
                <label>D 平滑<input id="param-kd-d" type="number" min="1" max="20" value="3" /></label>
              </div>
              <div class="indicator-colors">
                <label><span>K 線</span><input type="color" id="color-kd-k" value="#fbbf24" /></label>
                <label><span>D 線</span><input type="color" id="color-kd-d" value="#60a5fa" /></label>
              </div>
            </section>
            <section class="indicator-settings-group" data-indicator-section="rsi">
              <div class="indicator-settings-title"><strong>RSI</strong><span>Wilder 平滑</span></div>
              <label>週期<input id="param-rsi" type="number" min="2" max="120" value="14" /></label>
              <div class="indicator-colors">
                <label><span>線色</span><input type="color" id="color-rsi" value="#c084fc" /></label>
              </div>
            </section>
            <section class="indicator-settings-group" data-indicator-section="macd">
              <div class="indicator-settings-title"><strong>MACD</strong><span>12, 26, 9</span></div>
              <div class="indicator-grid-3">
                <label>快線<input id="param-macd-fast" type="number" min="2" max="100" value="12" /></label>
                <label>慢線<input id="param-macd-slow" type="number" min="3" max="250" value="26" /></label>
                <label>訊號<input id="param-macd-signal" type="number" min="2" max="100" value="9" /></label>
              </div>
              <div class="indicator-colors">
                <label><span>MACD</span><input type="color" id="color-macd" value="#5eead4" /></label>
                <label><span>Signal</span><input type="color" id="color-macd-signal" value="#fbbf24" /></label>
                <label><span>正柱</span><input type="color" id="color-macd-up" value="#134e4a" /></label>
                <label><span>負柱</span><input type="color" id="color-macd-down" value="#7f1d1d" /></label>
              </div>
            </section>
            <section class="indicator-settings-group" data-indicator-section="volume">
              <div class="indicator-settings-title"><strong>成交量均線</strong><span>Volume MA</span></div>
              <label>週期<input id="param-volume-ma" type="number" min="2" max="250" value="20" /></label>
              <div class="indicator-colors">
                <label><span>上漲量</span><input type="color" id="color-volume-up" value="#5eead4" /></label>
                <label><span>下跌量</span><input type="color" id="color-volume-down" value="#fb7185" /></label>
                <label><span>量均線</span><input type="color" id="color-volume-ma" value="#fbbf24" /></label>
              </div>
            </section>
            <section class="indicator-settings-group" data-indicator-section="pivots">
              <div class="indicator-settings-title">
                <strong>高低價（波段高低點）</strong><span>左右各 N 根 K 線；顯示價格標記</span>
              </div>
              <div class="indicator-grid-2">
                <label>左側<input id="param-pivot-left" type="number" min="1" max="50" value="5" /></label>
                <label>右側<input id="param-pivot-right" type="number" min="1" max="50" value="5" /></label>
              </div>
              <div class="indicator-colors">
                <label><span>高點</span><input type="color" id="color-pivot-high" value="#fbbf24" /></label>
                <label><span>低點</span><input type="color" id="color-pivot-low" value="#5eead4" /></label>
              </div>
            </section>
          </div>
          </div>
          <footer class="indicator-modal-foot">
            <span id="param-status" class="faint"></span>
            <div>
              <button type="button" id="param-reset">回復預設</button>
              <button type="button" id="param-cancel">取消</button>
              <button type="button" id="param-apply" class="primary">套用</button>
            </div>
          </footer>
        </div>
      </div>
    </section>
    <section id="stock-financial" class="stock-panel">
      <div id="stock-fin-summary" class="stock-cards"></div>
      <div class="stock-two-col">
        <div>
          <h2>DuPont 分析</h2>
          <div id="stock-dupont" class="stock-table"></div>
        </div>
        <div>
          <h2>估值與風險</h2>
          <div id="stock-fin-valuation" class="stock-table"></div>
          <div id="stock-risk" class="stock-table"></div>
        </div>
      </div>
      <h2>會計比率（近 12 季）</h2>
      <div id="stock-ratios" class="stock-table"></div>
      <h2>指標公式與意義</h2>
      <div id="stock-ratio-notes" class="ratio-notes"></div>
      <p id="stock-fin-note" class="faint">財報為期別資料，公告日未確認；僅供描述，不用於回測。</p>
    </section>
    <section id="stock-recent" class="stock-panel">
      <div class="stock-controls">
        <span>類型</span>
        <button type="button" data-event-type="all" class="active">全部</button>
        <button type="button" data-event-type="revenue">營收</button>
        <button type="button" data-event-type="limit_up">漲停</button>
        <button type="button" data-event-type="limit_down">跌停</button>
        <button type="button" data-event-type="volume_spike">爆量</button>
        <button type="button" data-event-type="delisting">下市</button>
      </div>
      <div id="stock-events" class="stock-events"></div>
    </section>
    <section id="stock-research" class="stock-panel">
      <div id="stock-research-body" class="stock-research"></div>
      <p class="faint">本頁為單一個股的描述性資訊，不構成策略績效或投資建議。</p>
    </section>
    <section id="stock-market-context" class="stock-context">
      <div class="context-grid">
        <div class="context-column">
          <h2>與大盤比較</h2>
          <div id="context-relative" class="context-relative"></div>
        </div>
        <div class="context-column">
          <h2>月／季／年線位置</h2>
          <div id="context-ma" class="context-ma"></div>
        </div>
      </div>
      <h2>52 週新高／新低</h2>
      <div id="context-range" class="context-range"></div>
    </section>
    <footer class="stock-foot">
      <span>資料來源：FinMind（原始來源含臺灣證券交易所等）</span>
      <span>圖表：
      <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView Lightweight Charts</a>
      （Apache 2.0） · 非投資建議</span>
    </footer>
  </main>
  <div id="chart-context-menu" class="chart-context-menu" role="menu" hidden>
    <button type="button" data-chart-action="settings" role="menuitem">Settings</button>
    <button type="button" data-chart-action="save" role="menuitem">Save chart image</button>
    <button type="button" data-chart-action="copy" role="menuitem">Copy chart image</button>
  </div>
  <div id="chart-action-toast" class="chart-action-toast" role="status" aria-live="polite"></div>
  <div id="stock-quick-search" class="stock-quick-search" role="dialog" aria-label="快速切換股票" hidden>
    <div class="stock-quick-input-row">
      <input id="stock-quick-input" type="search" autocomplete="off" spellcheck="false"
        placeholder="輸入代號或名稱，例如 2303、聯" />
      <kbd>Esc</kbd>
    </div>
    <div id="stock-quick-results" class="stock-quick-results"></div>
    <div class="stock-quick-hint">↑↓ 選擇 · Enter 切換 · Esc 關閉</div>
  </div>
  <script src="/static/vendor/lightweight-charts.standalone.production.js"></script>
  <script src="/static/vendor/katex/katex.min.js"></script>
  <script src="/static/stock.js?v=20261210e"></script>
</body>
</html>"""
    return HTMLResponse(body)


def _escape(value: Any) -> str:
    import html

    return html.escape(str(value))


def include_router(app: Any) -> None:
    """將個股路由掛到主控制台。"""
    app.include_router(router)
