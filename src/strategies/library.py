"""交易策略庫、單檔訊號與市場 regime 分級。"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
import yaml

from src.backtest.costs import trade_cost
from src.config import PROJECT_ROOT, Config
from src.indicators.technical import bollinger, kd, macd, rsi, sma
from src.research.metrics import performance_stats

STRATEGY_CONFIG = PROJECT_ROOT / "config" / "strategies.yaml"
OVERRIDES_CONFIG = PROJECT_ROOT / "config" / "strategy_overrides.yaml"


@dataclass(frozen=True)
class StrategySpec:
    key: str
    label: str
    description: str
    params: dict[str, Any]
    category: str = "未分類"
    tags: tuple[str, ...] = field(default_factory=tuple)
    status: str = "active"
    enabled: bool = True
    notes: str = ""
    updated_at: str | None = None
    builtin: bool = True


@lru_cache(maxsize=1)
def load_strategy_config() -> dict[str, Any]:
    payload = yaml.safe_load(STRATEGY_CONFIG.read_text(encoding="utf-8")) or {}
    return payload


@lru_cache(maxsize=1)
def _load_overrides() -> dict[str, Any]:
    if not OVERRIDES_CONFIG.is_file():
        return {}
    payload = yaml.safe_load(OVERRIDES_CONFIG.read_text(encoding="utf-8")) or {}
    values = payload.get("strategies", payload)
    return values if isinstance(values, dict) else {}


@lru_cache(maxsize=1)
def strategy_specs() -> list[StrategySpec]:
    payload = load_strategy_config().get("strategies", {})
    overrides = _load_overrides()
    updated_at = (
        pd.Timestamp(OVERRIDES_CONFIG.stat().st_mtime, unit="s", tz="UTC")
        .tz_convert("Asia/Taipei")
        .isoformat(timespec="seconds")
        if OVERRIDES_CONFIG.is_file()
        else None
    )
    specs: list[StrategySpec] = []
    for key, value in payload.items():
        override = overrides.get(str(key), {}) or {}
        merged = dict(value.get("params", {}))
        merged.update(override.get("params", {}) or {})
        tags = override.get("tags", value.get("tags", [])) or []
        specs.append(
            StrategySpec(
                key=str(key),
                label=str(value.get("label", key)),
                description=str(value.get("description", "")),
                params=merged,
                category=str(override.get("category", value.get("category", "未分類"))),
                tags=tuple(str(item) for item in tags),
                status=str(override.get("status", value.get("status", "active"))),
                enabled=bool(override.get("enabled", value.get("enabled", True))),
                notes=str(override.get("notes", "")),
                updated_at=updated_at,
                builtin=True,
            )
        )
    return specs


def save_strategy_override(
    key: str,
    *,
    params: dict[str, Any] | None = None,
    status: str | None = None,
    enabled: bool | None = None,
    tags: list[str] | None = None,
    notes: str | None = None,
) -> None:
    """儲存策略管理設定到 local override；不改動 tracked 預設檔。"""
    specs = {spec.key: spec for spec in strategy_specs()}
    if key not in specs:
        raise ValueError(f"未知策略：{key}")
    if status is not None and status not in {"active", "draft", "archived"}:
        raise ValueError("status 必須是 active／draft／archived")
    base = specs[key]
    if params is not None:
        unknown = set(params) - set(base.params)
        if unknown:
            raise ValueError(f"未知參數：{sorted(unknown)}")
        cleaned: dict[str, float | int] = {}
        for name, value in params.items():
            number = float(value)
            if not 1 <= number <= 500:
                raise ValueError(f"參數 {name} 需介於 1–500")
            cleaned[name] = int(number) if number.is_integer() else number
        if {"fast", "slow"} <= set(cleaned) and cleaned["fast"] >= cleaned["slow"]:
            raise ValueError("fast 必須小於 slow")
        params = cleaned
    overrides = _load_overrides()
    entry = dict(overrides.get(key, {}) or {})
    if params is not None:
        entry["params"] = {**base.params, **params}
    if status is not None:
        entry["status"] = status
    if enabled is not None:
        entry["enabled"] = bool(enabled)
    if tags is not None:
        entry["tags"] = [str(item) for item in tags]
    if notes is not None:
        entry["notes"] = str(notes)
    overrides[key] = entry
    OVERRIDES_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    temp = OVERRIDES_CONFIG.with_suffix(".yaml.tmp")
    temp.write_text(
        yaml.safe_dump({"strategies": overrides}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    temp.replace(OVERRIDES_CONFIG)
    _clear_strategy_caches()


def reset_strategy_override(key: str) -> None:
    """移除策略 override，回到 `config/strategies.yaml` 預設。"""
    overrides = _load_overrides()
    overrides.pop(key, None)
    OVERRIDES_CONFIG.write_text(
        yaml.safe_dump({"strategies": overrides}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    _clear_strategy_caches()


def _clear_strategy_caches() -> None:
    load_strategy_config.cache_clear()
    _load_overrides.cache_clear()
    strategy_specs.cache_clear()


def strategy_detail(key: str) -> dict[str, Any]:
    specs = {spec.key: spec for spec in strategy_specs()}
    if key not in specs:
        raise ValueError(f"未知策略：{key}")
    spec = specs[key]
    return {
        "key": spec.key,
        "label": spec.label,
        "description": spec.description,
        "category": spec.category,
        "tags": list(spec.tags),
        "status": spec.status,
        "enabled": spec.enabled,
        "notes": spec.notes,
        "params": spec.params,
        "updated_at": spec.updated_at,
        "builtin": spec.builtin,
    }


def _entry_exit(target: np.ndarray) -> np.ndarray:
    """由目標部位陣列產生 1=進場、-1=出場、0=不變。"""
    signal = np.zeros(len(target), dtype=np.int8)
    if len(target):
        signal[0] = target[0]
        signal[1:] = target[1:] - target[:-1]
    return signal


def generate_signals(
    prices: pd.DataFrame, key: str, params: dict[str, Any] | None = None
) -> pd.DataFrame:
    """產生目標部位與進出場訊號；訊號在收盤計算，下一個開盤執行。"""
    specs = {spec.key: spec for spec in strategy_specs()}
    if key not in specs:
        raise ValueError(f"未知策略：{key}")
    merged = dict(specs[key].params)
    merged.update(params or {})
    frame = prices.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date").reset_index(drop=True)
    close = frame["close_adj"].astype(float)
    length = len(frame)
    target = np.zeros(length, dtype=np.int8)
    signal = np.zeros(length, dtype=np.int8)

    if key == "sma_cross":
        fast = sma(close, int(merged["fast"]))
        slow = sma(close, int(merged["slow"]))
        target = (fast > slow).fillna(False).to_numpy(dtype=bool).astype(np.int8)
        signal = _entry_exit(target)
    elif key == "macd_cross":
        values = macd(
            close,
            fast=int(merged["fast"]),
            slow=int(merged["slow"]),
            signal=int(merged["signal"]),
        )
        target = (
            (values["macd"] > values["signal"])
            .fillna(False)
            .to_numpy(dtype=bool)
            .astype(np.int8)
        )
        signal = _entry_exit(target)
    elif key == "rsi_reversion":
        values = rsi(close, int(merged["window"])).to_numpy(dtype=float)
        holding = 0
        for index, value in enumerate(values):
            if np.isnan(value):
                target[index] = holding
                continue
            if not holding and value < float(merged["entry"]):
                holding = 1
                signal[index] = 1
            elif holding and value > float(merged["exit"]):
                holding = 0
                signal[index] = -1
            target[index] = holding
    elif key == "bollinger_reversion":
        bands = bollinger(
            close, window=int(merged["window"]), num_std=float(merged["std"])
        )
        close_values = close.to_numpy(dtype=float)
        lower = bands["lower"].to_numpy(dtype=float)
        middle = bands["middle"].to_numpy(dtype=float)
        holding = 0
        for index in range(length):
            if np.isnan(lower[index]):
                target[index] = holding
                continue
            if not holding and close_values[index] < lower[index]:
                holding = 1
                signal[index] = 1
            elif holding and close_values[index] > middle[index]:
                holding = 0
                signal[index] = -1
            target[index] = holding
    elif key == "kd_cross":
        values = kd(
            frame["high_adj"].astype(float),
            frame["low_adj"].astype(float),
            close,
            window=int(merged["window"]),
            k_smooth=int(merged["k_smooth"]),
            d_smooth=int(merged["d_smooth"]),
        )
        target = (
            (values["k"] > values["d"])
            .fillna(False)
            .to_numpy(dtype=bool)
            .astype(np.int8)
        )
        signal = _entry_exit(target)
    elif key == "breakout":
        window = int(merged["window"])
        upper = (
            frame["high_adj"]
            .astype(float)
            .rolling(window, min_periods=window)
            .max()
            .shift(1)
            .to_numpy(dtype=float)
        )
        lower = (
            frame["low_adj"]
            .astype(float)
            .rolling(window, min_periods=window)
            .min()
            .shift(1)
            .to_numpy(dtype=float)
        )
        close_values = close.to_numpy(dtype=float)
        holding = 0
        for index in range(length):
            if np.isnan(upper[index]):
                target[index] = holding
                continue
            if not holding and close_values[index] > upper[index]:
                holding = 1
                signal[index] = 1
            elif holding and close_values[index] < lower[index]:
                holding = 0
                signal[index] = -1
            target[index] = holding
    else:  # pragma: no cover - 由上面的 registry 限定
        raise ValueError(f"未實作策略：{key}")

    frame["target"] = target.astype(int)
    frame["signal"] = signal.astype(int)
    frame["reason"] = np.where(signal > 0, "entry", np.where(signal < 0, "exit", ""))
    return frame


def backtest_stock(
    prices: pd.DataFrame, signals: pd.DataFrame, cfg: Config, portfolio_value: float | None = None
) -> pd.DataFrame:
    """單檔 long/flat 回測：訊號收盤產生，下一個開盤執行；含成本。

    這個函式供策略庫與研究使用；個股頁只顯示訊號，不顯示單檔績效（規則 10）。
    """
    frame = signals.loc[:, ["date", "target", "signal"]].copy()
    frame["date"] = pd.to_datetime(frame["date"])
    price = prices.copy()
    price["date"] = pd.to_datetime(price["date"])
    price = price.sort_values("date")
    frame = frame.merge(price.loc[:, ["date", "open_adj", "turnover_twd"]], on="date", how="left")
    frame = frame.sort_values("date").reset_index(drop=True)
    value = float(portfolio_value or cfg.require("research.portfolio_value_twd"))
    frame["open_return"] = frame["open_adj"].pct_change().shift(-1)
    frame["position"] = frame["target"].shift(1).fillna(0).astype(int)
    frame["trade"] = frame["position"].diff().fillna(frame["position"]).astype(int)
    frame["adv60"] = frame["turnover_twd"].rolling(60, min_periods=20).mean().shift(1)
    trade = frame["trade"].to_numpy(dtype=np.int64)
    adv = frame["adv60"].to_numpy(dtype=float)
    cost = np.zeros(len(frame), dtype=float)
    for index in np.flatnonzero((trade != 0) & np.isfinite(adv)):
        cost[index] = (
            trade_cost(
                value,
                is_buy=trade[index] > 0,
                cfg=cfg,
                adv_twd=float(adv[index]),
            )
            / value
        )
    frame["cost"] = cost
    frame["net_return"] = frame["position"] * frame["open_return"].fillna(0.0) - frame["cost"]
    frame["equity"] = (1.0 + frame["net_return"]).cumprod()
    return frame


def strategy_metrics(returns: pd.Series) -> dict[str, float]:
    stats = performance_stats(returns)
    return {
        "n_days": float(len(returns.dropna())),
        "annualized_return": stats["annualized_return"],
        "annualized_vol": stats["annualized_vol"],
        "sharpe": stats["sharpe"],
        "max_drawdown": stats["max_drawdown"],
        "hit_rate": stats["hit_rate"],
    }


def regime_labels(benchmark: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """TAIEX 的趨勢／波動 regime；利率 regime 無資料時標 N/A。"""
    payload = load_strategy_config().get("regimes", {})
    frame = benchmark.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date").set_index("date")
    close = frame["close"].astype(float)
    ma_days = int(payload.get("trend_ma_days", 200))
    slope_days = int(payload.get("trend_slope_days", 20))
    ma = close.rolling(ma_days, min_periods=ma_days).mean()
    slope = ma - ma.shift(slope_days)
    trend = pd.Series("盤整", index=frame.index)
    trend.loc[(close > ma) & (slope > 0)] = "多頭"
    trend.loc[(close < ma) & (slope < 0)] = "空頭"
    vol_window = int(payload.get("volatility_window", 20))
    vol = close.pct_change().rolling(vol_window, min_periods=vol_window).std() * np.sqrt(252)
    low = float(payload.get("volatility_low", 0.15))
    high = float(payload.get("volatility_high", 0.25))
    volatility = pd.Series("中波動", index=frame.index)
    volatility.loc[vol < low] = "低波動"
    volatility.loc[vol > high] = "高波動"
    return pd.DataFrame(
        {
            "trend": trend.shift(1).fillna("盤整"),
            "volatility": volatility.shift(1).fillna("中波動"),
            "interest_rate": "N/A",
        }
    )


def grade_sharpe(sharpe: float | None) -> str:
    if sharpe is None or not np.isfinite(sharpe):
        return "N/A"
    payload = load_strategy_config().get("grades", {})
    if sharpe >= float(payload.get("A", 1.5)):
        return "A"
    if sharpe >= float(payload.get("B", 0.75)):
        return "B"
    if sharpe >= float(payload.get("C", 0.0)):
        return "C"
    if sharpe >= float(payload.get("D", -0.75)):
        return "D"
    return "E"


def strategy_regime_table(
    cfg: Config,
    strategy_key: str,
    prices: pd.DataFrame,
    universe: pd.DataFrame,
    benchmark: pd.DataFrame,
) -> dict[str, Any]:
    """對 pilot 宇宙做等權 long/flat 策略回測，回傳 regime 績效與 A–E 分級。"""
    if strategy_key not in {spec.key for spec in strategy_specs()}:
        raise ValueError(f"未知策略：{strategy_key}")
    frames: list[pd.Series] = []
    for stock_id in universe["stock_id"].astype(str).unique():
        stock_prices = prices.loc[prices["stock_id"].astype(str) == stock_id].copy()
        if len(stock_prices) < 260:
            continue
        signals = generate_signals(stock_prices, strategy_key)
        result = backtest_stock(stock_prices, signals, cfg)
        series = result.set_index("date")["net_return"].rename(stock_id)
        frames.append(series)
    if not frames:
        raise ValueError("沒有足夠資料回測")
    portfolio = pd.concat(frames, axis=1).mean(axis=1).sort_index()
    labels = regime_labels(benchmark, cfg)
    merged = labels.join(portfolio.rename("return"), how="inner").dropna(subset=["return"])
    rows: list[dict[str, Any]] = []
    for dimension, column in (
        ("趨勢", "trend"),
        ("波動率", "volatility"),
        ("利率", "interest_rate"),
    ):
        if dimension == "利率":
            rows.append(
                {
                    "dimension": dimension,
                    "bucket": "N/A",
                    "n_days": 0,
                    "annualized_return": None,
                    "sharpe": None,
                    "max_drawdown": None,
                    "grade": "N/A",
                }
            )
            continue
        for bucket in merged[column].dropna().unique():
            subset = merged.loc[merged[column] == bucket, "return"]
            stats = strategy_metrics(subset)
            rows.append(
                {
                    "dimension": dimension,
                    "bucket": str(bucket),
                    "n_days": int(stats["n_days"]),
                    "annualized_return": stats["annualized_return"],
                    "sharpe": stats["sharpe"],
                    "max_drawdown": stats["max_drawdown"],
                    "grade": grade_sharpe(stats["sharpe"]),
                }
            )
    overall = strategy_metrics(portfolio)
    return {
        "strategy": strategy_key,
        "overall": overall,
        "regimes": rows,
        "interest_rate_note": "利率 regime 需要可驗證歷史利率資料；目前未接入，標 N/A。",
    }
