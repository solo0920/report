"""Barra-style 風險模型的資料層。

只讀本地 clean 表與 raw JSON；不呼叫外部 API。
所有曝露在 t 月底計算，報酬在 t+1 月實現。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.config import PROJECT_ROOT
from src.data.holdout import assert_research_window


@dataclass
class RiskData:
    daily_returns: pd.DataFrame
    benchmark_daily_returns: pd.Series
    monthly_returns: pd.DataFrame
    monthly_close: pd.DataFrame
    valuation: dict[str, pd.DataFrame]
    adv: pd.DataFrame
    market_cap: pd.DataFrame
    benchmark_returns: pd.Series
    industry: pd.Series
    shares_available: bool


def _read(path: Path) -> pd.DataFrame:
    if not path.is_file():
        return pd.DataFrame()
    return pd.read_parquet(path)


def _month_end(frame: pd.DataFrame, value: str) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame()
    data = frame.copy()
    data["date"] = pd.to_datetime(data["date"])
    data["month"] = data["date"].dt.to_period("M")
    data = data.dropna(subset=[value])
    data = data.sort_values(["stock_id", "date"]).groupby(["stock_id", "month"]).tail(1)
    return data.pivot(index="month", columns="stock_id", values=value).sort_index()


def _raw_close(
    stock_ids: list[str],
    *,
    start: str,
    end: str,
) -> pd.DataFrame:
    """從原始 FinMind JSON 取未還原收盤價；只保留研究期間。"""
    directory = PROJECT_ROOT / "data" / "raw" / "finmind" / "TaiwanStockPrice"
    rows: list[pd.DataFrame] = []
    for stock_id in stock_ids:
        files = sorted(directory.glob(f"{stock_id}_*.json"))
        if not files:
            continue
        try:
            payload = json.loads(files[-1].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        data = payload.get("data", [])
        if not data:
            continue
        frame = pd.DataFrame(data)
        if "date" not in frame or "close" not in frame:
            continue
        frame = frame.loc[:, ["date", "close"]].copy()
        frame["stock_id"] = stock_id
        frame["close_raw"] = pd.to_numeric(frame["close"], errors="coerce")
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        rows.append(frame.loc[:, ["stock_id", "date", "close_raw"]])
    if not rows:
        return pd.DataFrame(columns=["stock_id", "date", "close_raw"])
    frame = pd.concat(rows, ignore_index=True).dropna(subset=["date", "close_raw"])
    frame = frame.loc[
        (frame["date"] >= pd.Timestamp(start)) & (frame["date"] <= pd.Timestamp(end))
    ]
    return frame


def _shares(clean_dir: Path, *, start: str, end: str) -> pd.DataFrame:
    paths = [
        clean_dir / "shareholding.parquet",
        clean_dir / "governance" / "shareholding.parquet",
        PROJECT_ROOT / "data" / "clean" / "shareholding.parquet",
    ]
    path = next((item for item in paths if item.is_file()), None)
    if path is None:
        return pd.DataFrame(columns=["stock_id", "date", "shares"])
    frame = pd.read_parquet(path)
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.loc[
        (frame["date"] >= pd.Timestamp(start)) & (frame["date"] <= pd.Timestamp(end))
    ]
    return frame.loc[:, ["stock_id", "date", "shares"]].dropna()


def apply_gap_mask(
    monthly_returns: pd.DataFrame,
    decisions_path: Path,
    *,
    decisions: tuple[str, ...] = ("open", "exclude_data_error"),
) -> int:
    """把指定 gap 決策的股票月份設為缺值；回傳遮罩筆數。"""
    if not decisions_path.is_file():
        return 0
    frame = pd.read_csv(decisions_path)
    if not {"stock_id", "date", "decision"} <= set(frame.columns):
        return 0
    subset = frame.loc[frame["decision"].astype(str).isin(decisions)]
    count = 0
    for row in subset.itertuples(index=False):
        try:
            month = pd.Timestamp(row.date).to_period("M")
        except (TypeError, ValueError):
            continue
        stock = str(row.stock_id)
        if month in monthly_returns.index and stock in monthly_returns.columns:
            monthly_returns.loc[month, stock] = float("nan")
            count += 1
    return count


def load_risk_data(
    clean_dir: Path,
    *,
    start: str = "2013-01-01",
    end: str = "2024-12-31",
    use_shares: bool = True,
    allow_holdout: bool = False,
    holdout_run_id: str | None = None,
) -> RiskData:
    """建立月頻報酬、估值、ADV、總市值與產業資料。

    `allow_holdout` 只供未來的專用 holdout 驗證腳本使用；一般研究與診斷
    傳入 2025 以後的日期會直接拋出 `HoldoutAccessError`。
    """
    assert_research_window(
        start,
        end,
        allow_holdout=allow_holdout,
        holdout_run_id=holdout_run_id,
    )
    prices = _read(clean_dir / "daily_prices.parquet")
    if prices.empty:
        raise FileNotFoundError(f"缺少 {clean_dir / 'daily_prices.parquet'}")
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices.loc[
        (prices["date"] >= pd.Timestamp(start)) & (prices["date"] <= pd.Timestamp(end))
    ].copy()
    benchmark = _read(clean_dir / "benchmark_index.parquet")
    benchmark["date"] = pd.to_datetime(benchmark["date"])
    benchmark = benchmark.loc[
        (benchmark["date"] >= pd.Timestamp(start)) & (benchmark["date"] <= pd.Timestamp(end))
    ].sort_values("date")

    close = _month_end(prices, "close_adj")
    monthly_returns = close.pct_change(fill_method=None)
    daily_close = prices.pivot_table(index="date", columns="stock_id", values="close_adj", aggfunc="last")
    daily_returns = daily_close.pct_change(fill_method=None)
    benchmark_daily = benchmark.set_index("date")["close"].pct_change(fill_method=None)
    benchmark_close = benchmark.set_index("date")["close"]
    benchmark_monthly = benchmark_close.resample("ME").last().pct_change(fill_method=None)

    prices["adv60"] = prices.sort_values("date").groupby("stock_id")["turnover_twd"].transform(
        lambda series: series.rolling(60, min_periods=20).mean()
    )
    adv = _month_end(prices, "adv60")

    valuation_path = clean_dir / "daily_valuation.parquet"
    valuation_frame = _read(valuation_path)
    valuation: dict[str, pd.DataFrame] = {}
    if not valuation_frame.empty:
        valuation_frame["date"] = pd.to_datetime(valuation_frame["date"])
        valuation_frame = valuation_frame.loc[
            (valuation_frame["date"] >= pd.Timestamp(start))
            & (valuation_frame["date"] <= pd.Timestamp(end))
        ]
        for column in ("pbr", "per", "dividend_yield"):
            if column in valuation_frame.columns:
                valuation[column] = _month_end(valuation_frame, column)

    industry = pd.Series(dtype="string")
    candidates = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    if candidates.is_file():
        frame = pd.read_csv(candidates, dtype={"stock_id": "string"})
        if {"stock_id", "industry"} <= set(frame.columns):
            industry = frame.set_index("stock_id")["industry"].astype("string")

    raw = _raw_close(list(close.columns), start=start, end=end)
    shares = (
        _shares(clean_dir, start=start, end=end)
        if use_shares
        else pd.DataFrame(columns=["stock_id", "date", "shares"])
    )
    market_cap = pd.DataFrame(index=close.index, columns=close.columns, dtype=float)
    shares_available = not shares.empty
    if not raw.empty and not shares.empty:
        raw["date"] = pd.to_datetime(raw["date"])
        raw = raw.sort_values(["stock_id", "date"])
        raw["month"] = raw["date"].dt.to_period("M")
        raw_month = raw.groupby(["stock_id", "month"]).tail(1).pivot(
            index="month", columns="stock_id", values="close_raw"
        )
        shares = shares.assign(month=shares["date"].dt.to_period("M"))
        share_panel = shares.pivot_table(
            index="month", columns="stock_id", values="shares", aggfunc="last"
        ).sort_index()
        share_panel = share_panel.reindex(close.index, method="ffill")
        raw_month = raw_month.reindex(close.index)
        market_cap = raw_month * share_panel

    return RiskData(
        daily_returns=daily_returns,
        benchmark_daily_returns=benchmark_daily,
        monthly_returns=monthly_returns,
        monthly_close=close,
        valuation=valuation,
        adv=adv,
        market_cap=market_cap,
        benchmark_returns=benchmark_monthly,
        industry=industry,
        shares_available=shares_available,
    )
