"""事件層 forward return 與月度投資組合。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.backtest.costs import trade_cost
from src.backtest.portfolio import cap_position_weights
from src.config import Config
from src.inference.quantiles import assign_quantile_groups
from src.signals.dates import trading_days_from_prices

_CONTROL_COLUMNS = (
    "surp",
    "gross_return",
    "adv60_twd",
    "log_adv60",
    "momentum_12_1",
    "reversal_1m",
    "book_to_price",
    "foreign_pre20",
    "trust_pre20",
)


def attach_forward_returns(
    events: pd.DataFrame,
    prices: pd.DataFrame,
    cfg: Config,
    holding_days: int | None = None,
    *,
    benchmark: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """加上進場價、出場價／日與毛報酬。

    進場：訊號日之後的下一個交易日開盤（由 resolve_entry_dates 決定）。
    出場：
      - 主版本（`backtest.holding_policy=next_rebalance`）：下次再平衡日開盤；
        相鄰 cohort 不重疊。
      - `holding_days` 有值時（R6 或測試）：進場日起算第 N 個交易日收盤。
    若進場日開盤漲停、或進場／出場缺價，`gross_return` 為 NaN。

    若有傳入 `benchmark`（date, close），另加 `benchmark_return`：
    以進場日與出場日的收盤指數計算；主版本出場為開盤，因此基準是
    close-to-close 近似，報告需揭露此 alignment 差異。
    """
    if "entry_date" not in events.columns:
        raise ValueError("事件表缺少 entry_date")
    _require_columns(prices, {"stock_id", "date", "open_adj", "close_adj", "open_limit_up"}, "日行情")

    calendar = trading_days_from_prices(prices)
    price_data = prices.assign(date=pd.to_datetime(prices["date"]).dt.normalize())
    open_wide = (
        price_data.pivot_table(index="date", columns="stock_id", values="open_adj", aggfunc="last")
        .reindex(calendar)
    )
    close_wide = (
        price_data.pivot_table(index="date", columns="stock_id", values="close_adj", aggfunc="last")
        .reindex(calendar)
    )
    limit_up_wide = (
        price_data.pivot_table(
            index="date", columns="stock_id", values="open_limit_up", aggfunc="last"
        )
        .reindex(calendar)
        .fillna(False)
        .astype(bool)
    )
    threshold = float(cfg.get("data_quality.max_abs_daily_return", 0.11))
    sorted_prices = price_data.sort_values(["stock_id", "date"])
    abnormal = (
        sorted_prices.assign(
            _ret=sorted_prices.groupby("stock_id")["close_adj"].pct_change(fill_method=None)
        )
        .assign(_abnormal=lambda frame: frame["_ret"].abs() > threshold)
        .pivot_table(index="date", columns="stock_id", values="_abnormal", aggfunc="max")
        .reindex(calendar)
        .fillna(False)
        .astype(bool)
    )
    abnormal_cumulative = abnormal.cumsum().to_numpy(dtype=float)

    if holding_days is not None:
        policy = "fixed"
        days = int(holding_days)
    else:
        policy = str(cfg.get("backtest.holding_policy", "fixed"))
        days = int(cfg.require("backtest.holding_days"))
    if policy not in {"fixed", "next_rebalance"}:
        raise ValueError("backtest.holding_policy 必須是 'fixed' 或 'next_rebalance'")
    if policy == "fixed" and days <= 0:
        raise ValueError("holding_days 必須為正數")

    entry_dates = pd.to_datetime(events["entry_date"])
    entry_positions = calendar.get_indexer(pd.DatetimeIndex(entry_dates))
    stock_positions = open_wide.columns.get_indexer(events["stock_id"].to_numpy())

    if policy == "next_rebalance":
        exit_dates = _next_rebalance_dates(events["revenue_month"], calendar, cfg)
        exit_positions = calendar.get_indexer(pd.DatetimeIndex(exit_dates))
        exit_wide = open_wide
        valid_exit = exit_positions > entry_positions
    else:
        exit_positions = entry_positions + days - 1
        exit_dates = pd.Series(
            np.where(
                (exit_positions >= 0) & (exit_positions < len(calendar)),
                calendar.to_numpy()[np.clip(exit_positions, 0, len(calendar) - 1)],
                np.datetime64("NaT"),
            ),
            index=events.index,
        )
        exit_wide = close_wide
        valid_exit = exit_positions >= entry_positions

    base_valid = (
        entry_dates.notna().to_numpy()
        & (entry_positions >= 0)
        & (exit_positions >= 0)
        & (exit_positions < len(calendar))
        & valid_exit
        & (stock_positions >= 0)
    )

    entry_price = _lookup(open_wide, entry_positions, stock_positions, base_valid)
    exit_price = _lookup(exit_wide, exit_positions, stock_positions, base_valid)
    limit_up = _lookup_bool(limit_up_wide, entry_positions, stock_positions, base_valid)
    safe_stock = np.clip(stock_positions, 0, abnormal_cumulative.shape[1] - 1)
    safe_start = np.clip(entry_positions, 0, len(calendar) - 1)
    window_end = exit_positions - 1 if policy == "next_rebalance" else exit_positions
    safe_end = np.clip(window_end, 0, len(calendar) - 1)
    end_flags = abnormal_cumulative[safe_end, safe_stock]
    start_flags = np.where(
        safe_start > 0,
        abnormal_cumulative[np.maximum(safe_start - 1, 0), safe_stock],
        0.0,
    )
    window_abnormal = ((end_flags - start_flags) > 0) & base_valid
    tradable = (
        base_valid
        & np.isfinite(entry_price)
        & np.isfinite(exit_price)
        & ~limit_up
        & ~window_abnormal
    )

    result = events.copy()
    result["entry_position"] = np.where(base_valid, entry_positions, -1)
    result["exit_position"] = np.where(base_valid, exit_positions, -1)
    result["exit_date"] = pd.Series(
        np.where(
            base_valid,
            calendar.to_numpy()[np.clip(exit_positions, 0, len(calendar) - 1)],
            np.datetime64("NaT"),
        ),
        index=result.index,
    )
    result["holding_days"] = np.where(
        base_valid,
        exit_positions - entry_positions + (1 if policy == "fixed" else 0),
        np.nan,
    )
    result["entry_price"] = entry_price
    result["exit_price"] = exit_price
    result["entry_limit_up"] = limit_up
    result["data_issue"] = window_abnormal
    result["entry_tradable"] = tradable
    result["gross_return"] = np.where(
        tradable, exit_price / np.where(entry_price > 0, entry_price, np.nan) - 1.0, np.nan
    )

    if benchmark is not None:
        _require_columns(benchmark, {"date", "close"}, "基準指數")
        bench = (
            benchmark.assign(date=pd.to_datetime(benchmark["date"]).dt.normalize())
            .dropna(subset=["date", "close"])
            .set_index("date")["close"]
            .sort_index()
        )
        bench = bench[~bench.index.duplicated(keep="last")]
        entry_close = _lookup_series(bench, entry_dates)
        exit_close = _lookup_series(bench, exit_dates)
        result["benchmark_return"] = np.where(
            np.isfinite(entry_close) & np.isfinite(exit_close) & (entry_close > 0),
            exit_close / np.where(entry_close > 0, entry_close, np.nan) - 1.0,
            np.nan,
        )
    return result


def monthly_portfolios(
    events: pd.DataFrame,
    cfg: Config,
    *,
    quantile_col: str = "surp",
    n_groups: int | None = None,
    min_names: int | None = None,
    holding_days: int | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """建立每月 SURP 分組等權重組合，回傳 (月報酬表, 事件報酬表)。

    - 進場時點：事件表的 entry_date 開盤；持有 N 個交易日到收盤。
    - 權重：等權，單檔部位 ≤ 5% ADV（以 research.portfolio_value_twd 換算）。
    - 成本：進場與出場各收一次手續費、稅與 ADV 分級滑價；淨報酬為主要結果。
    """
    groups = int(
        n_groups if n_groups is not None else cfg.get("research.n_quantile_groups", 5)
    )
    minimum = int(
        min_names if min_names is not None else cfg.get("research.min_names_per_month", 20)
    )
    portfolio_value = float(cfg.require("research.portfolio_value_twd"))
    min_adv = float(cfg.require("liquidity.min_adv_twd"))
    cap_pct = float(cfg.require("liquidity.position_cap_pct_of_adv"))
    sample = cfg.get("sample")

    if holding_days is not None:
        # 若呼叫端已用不同持有期計算 forward return，這裡不再改；僅作為註記。
        pass

    panel = events.loc[
        events[quantile_col].notna()
        & events["gross_return"].notna()
        & (events["adv60_twd"] >= min_adv)
    ].copy()
    panel = panel.loc[
        (panel["revenue_month"] >= pd.Timestamp(sample["in_sample_start"]))
        & (panel["revenue_month"] <= pd.Timestamp(sample["out_sample_end"]))
    ]
    panel = assign_quantile_groups(
        panel,
        factor=quantile_col,
        period="revenue_month",
        n_groups=groups,
        min_names=minimum,
    )
    panel["group"] = panel["group"].astype("Int64")

    rows: list[dict[str, object]] = []
    for period, month in panel.groupby("revenue_month", sort=True):
        if month["group"].notna().sum() < minimum:
            continue
        universe = _portfolio_row(month, cfg, portfolio_value, cap_pct)
        if universe is None:
            continue
        row: dict[str, object] = {
            "revenue_month": period,
            "n_universe": len(month),
            "universe_gross": universe["gross"],
            "universe_net": universe["net"],
            "universe_cost": universe["cost"],
            "universe_invested": universe["invested"],
            "turnover": 1.0,
        }
        for group in range(1, groups + 1):
            bucket = month.loc[month["group"] == group]
            if len(bucket) < 3:
                continue
            portfolio = _portfolio_row(bucket, cfg, portfolio_value, cap_pct)
            if portfolio is None:
                continue
            row[f"q{group}_gross"] = portfolio["gross"]
            row[f"q{group}_net"] = portfolio["net"]
            row[f"q{group}_cost"] = portfolio["cost"]
            row[f"q{group}_n"] = len(bucket)
            row[f"q{group}_invested"] = portfolio["invested"]
            if group in {1, 5}:
                # 50/50 口徑：每一腿使用一半資本，部位上限與成本也以半數規模重算。
                half = _portfolio_row(bucket, cfg, portfolio_value / 2.0, cap_pct)
                if half is not None:
                    row[f"q{group}_cost_50"] = half["cost"]
        if "q1_cost_50" in row and "q5_cost_50" in row:
            row["long_short_gross"] = row["q5_gross"] - row["q1_gross"]
            # 兩腿各 100% 名目：先算價差，再扣兩腿各自的完整成本。
            row["long_short_net"] = (
                row["long_short_gross"] - row["q5_cost"] - row["q1_cost"]
            )
            # 主要揭露口徑：50% 多、50% 空（總資本 100%）。
            row["long_short_gross_50"] = 0.5 * row["long_short_gross"]
            row["long_short_net_50"] = (
                0.5 * row["long_short_gross"] - 0.5 * (row["q5_cost_50"] + row["q1_cost_50"])
            )
            row["q5_excess_net"] = row["q5_net"] - row["universe_net"]
        rows.append(row)

    monthly = pd.DataFrame(rows).sort_values("revenue_month").reset_index(drop=True)
    if monthly.empty:
        return monthly, panel.reset_index(drop=True)
    if "benchmark_return" in panel.columns:
        benchmark = (
            panel.dropna(subset=["benchmark_return"])
            .groupby("revenue_month", sort=True)["benchmark_return"]
            .first()
        )
        monthly["benchmark_return"] = monthly["revenue_month"].map(benchmark)
        monthly["q5_excess_taiex_net"] = monthly["q5_net"] - monthly["benchmark_return"]
        monthly["universe_excess_taiex_net"] = (
            monthly["universe_net"] - monthly["benchmark_return"]
        )
    return monthly, panel.reset_index(drop=True)


def capped_weights(
    bucket: pd.DataFrame, cfg: Config, portfolio_value: float | None = None
) -> pd.Series:
    """回傳某組股票在 5% ADV 上限下的等權重（可能保留現金）。"""
    if bucket.empty:
        return pd.Series(dtype=float)
    value = float(
        portfolio_value
        if portfolio_value is not None
        else cfg.require("research.portfolio_value_twd")
    )
    cap_pct = float(cfg.require("liquidity.position_cap_pct_of_adv"))
    weights = pd.Series(1.0 / len(bucket), index=bucket["stock_id"].to_numpy(), dtype=float)
    adv = pd.Series(
        bucket["adv60_twd"].to_numpy(dtype=float), index=bucket["stock_id"].to_numpy()
    )
    return cap_position_weights(weights, adv, portfolio_value_twd=value, cap_pct_of_adv=cap_pct)


def _portfolio_row(
    bucket: pd.DataFrame, cfg: Config, portfolio_value: float, cap_pct: float
) -> dict[str, float] | None:
    if bucket.empty:
        return None
    capped = capped_weights(bucket, cfg, portfolio_value)
    returns = bucket.set_index("stock_id")["gross_return"]
    gross = float((capped * returns).sum())
    entry_values = capped * portfolio_value
    exit_values = entry_values * (1.0 + returns)
    costs = 0.0
    for stock_id in capped.index:
        entry_value = float(entry_values.loc[stock_id])
        exit_value = float(exit_values.loc[stock_id])
        adv_value = float(bucket.loc[bucket["stock_id"] == stock_id, "adv60_twd"].iloc[0])
        costs += trade_cost(entry_value, is_buy=True, adv_twd=adv_value, cfg=cfg)
        costs += trade_cost(exit_value, is_buy=False, adv_twd=adv_value, cfg=cfg)
    return {
        "gross": gross,
        "net": gross - costs / portfolio_value,
        "cost": costs / portfolio_value,
        "invested": float(capped.sum()),
        "cost_bps": costs / portfolio_value * 10_000.0,
    }


def _lookup(
    wide: pd.DataFrame, positions: np.ndarray, stock_positions: np.ndarray, valid: np.ndarray
) -> np.ndarray:
    values = np.full(len(positions), np.nan)
    rows = np.flatnonzero(valid & (positions >= 0) & (stock_positions >= 0))
    if len(rows):
        values[rows] = wide.to_numpy(dtype=float)[positions[rows], stock_positions[rows]]
    return values


def _lookup_bool(
    wide: pd.DataFrame, positions: np.ndarray, stock_positions: np.ndarray, valid: np.ndarray
) -> np.ndarray:
    values = np.zeros(len(positions), dtype=bool)
    rows = np.flatnonzero(valid & (positions >= 0) & (stock_positions >= 0))
    if len(rows):
        values[rows] = wide.to_numpy(dtype=bool)[positions[rows], stock_positions[rows]]
    return values


def _next_rebalance_dates(
    revenue_month: pd.Series, calendar: pd.DatetimeIndex, cfg: Config
) -> pd.Series:
    """計算每個 revenue month 的下一次再平衡進場日（開盤）。

    主版本採保守公告日：M 月的訊號在 M+1 月 11 日後進場，下一次再平衡是
    M+2 月 11 日後的第一個交易日。`next_rebalance` 目前只支援 conservative；
    R5 實際公告日版本需要逐檔 entry，不能使用這個均一日期。
    """
    policy = cfg.require("events.announcement_date_policy")
    if policy != "conservative":
        raise ValueError("next_rebalance 持有目前只支援 conservative 公告日政策")
    months = pd.to_datetime(revenue_month, errors="coerce")
    if months.isna().any():
        raise ValueError("revenue_month 有無法解析的日期")
    periods = pd.PeriodIndex(months, freq="M") + 2
    entry_day = int(cfg.require("events.conservative_entry_day"))
    signal = periods.to_timestamp() + pd.to_timedelta(entry_day - 1, unit="D")
    positions = calendar.searchsorted(pd.DatetimeIndex(signal), side="left")
    values = np.full(len(positions), np.datetime64("NaT"), dtype="datetime64[ns]")
    valid = positions < len(calendar)
    values[valid] = calendar.to_numpy()[positions[valid]]
    return pd.Series(values, index=revenue_month.index)


def _lookup_series(series: pd.Series, dates: pd.Series) -> np.ndarray:
    """依日期 lookup 一個 time series；缺日期回傳 NaN。"""
    index = pd.DatetimeIndex(pd.to_datetime(dates)).normalize()
    return series.reindex(index).to_numpy(dtype=float)


def _require_columns(frame: pd.DataFrame, required: set[str], label: str) -> None:
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"{label}缺少欄位：{sorted(missing)}")
