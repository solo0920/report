"""SURP（標準化營收意外驚喜）計算。

主版本定義（SPEC.md 第 2 節）：
    YoY_t     = Rev_t / Rev_{t-12} - 1
    E[YoY_t]  = 過去 3 個月 YoY 平均（不含當月）
    SURP_t    = (YoY_t - E[YoY_t]) / max(σ_12m, σ_floor)
    σ_12m     = 過去 12 個月 YoY 標準差（不含當月）
最後對每月橫斷面做 1%／99% 縮尾。

Point-in-time：第 t 月的特徵只使用 t 月及以前的營收；σ 與期望值皆排除當月，
因此當月資料不會回饋到自己的分母。缺月以日曆月對齊（不是 row shift），
避免資料缺漏時誤用不同月份的基期。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Config

_REQUIRED_COLUMNS = ("stock_id", "revenue_month", "revenue")
_OUTPUT_COLUMNS = (
    "stock_id",
    "revenue_month",
    "revenue",
    "announce_date",
    "yoy",
    "expected_yoy",
    "sigma_yoy",
    "surp_raw",
    "surp",
)


def compute_surp(revenue: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """計算每檔股票每月的 SURP。

    輸入：月營收表，至少含 stock_id、revenue_month、revenue；若含 announce_date 會保留。
          參數全部讀自設定檔：yoy_lag_months、expectation_months、sigma_window、
          sigma_ddof、sigma_floor、min_base_revenue_twd、winsor_quantiles。
    輸出：欄位見 `_OUTPUT_COLUMNS`；`surp` 為每月橫斷面縮尾後的主版本因子。
          每個 (stock_id, revenue_month) 一列，只保留實際有營收資料的月份。

    輸入時點：t 月營收（及其以前）。
    輸出時點：t 月營收公告後；不含任何 t 月以後的資訊。
    """
    _require_columns(revenue, _REQUIRED_COLUMNS)
    if revenue.empty:
        empty = pd.DataFrame(
            {
                "stock_id": pd.Series(dtype="string"),
                "revenue_month": pd.Series(dtype="datetime64[ns]"),
                "revenue": pd.Series(dtype="float64"),
                "announce_date": pd.Series(dtype="datetime64[ns]"),
                "yoy": pd.Series(dtype="float64"),
                "expected_yoy": pd.Series(dtype="float64"),
                "sigma_yoy": pd.Series(dtype="float64"),
                "surp_raw": pd.Series(dtype="float64"),
                "surp": pd.Series(dtype="float64"),
            }
        )
        return empty.loc[:, list(_OUTPUT_COLUMNS)]

    lag = int(cfg.require("surp.yoy_lag_months"))
    expectation_months = int(cfg.require("surp.expectation_months"))
    sigma_window = int(cfg.require("surp.sigma_window"))
    ddof = int(cfg.require("surp.sigma_ddof"))
    if ddof >= sigma_window:
        raise ValueError("surp.sigma_ddof 必須小於 surp.sigma_window")
    base_floor = float(cfg.require("surp.min_base_revenue_twd"))
    if base_floor < 0:
        raise ValueError("surp.min_base_revenue_twd 不可為負")
    sigma_floor = float(cfg.require("surp.sigma_floor"))
    if sigma_floor <= 0:
        raise ValueError("surp.sigma_floor 必須為正數（避免分母趨近零）")

    wanted = [*_REQUIRED_COLUMNS]
    if "announce_date" in revenue.columns:
        wanted.append("announce_date")
    frame = revenue.loc[:, wanted].copy()
    if not pd.api.types.is_numeric_dtype(frame["revenue"]):
        raise ValueError("revenue 必須是數值欄位")
    if frame.duplicated(["stock_id", "revenue_month"]).any():
        raise ValueError("月營收表主鍵 (stock_id, revenue_month) 有重複")
    frame["revenue_month"] = pd.to_datetime(frame["revenue_month"]).dt.to_period("M")
    if "announce_date" in frame.columns:
        frame["announce_date"] = pd.to_datetime(frame["announce_date"], errors="coerce")
    else:
        frame["announce_date"] = pd.NaT

    revenue_basis = str(cfg.get("surp.revenue_basis", "monthly"))
    combine_jan_feb = bool(cfg.get("surp.combine_jan_feb", False))
    if combine_jan_feb:
        if revenue_basis != "monthly":
            raise ValueError("surp.combine_jan_feb 只支援 revenue_basis=monthly")
        frame = _combine_jan_feb(frame)
    if revenue_basis == "cumulative":
        frame = frame.sort_values(["stock_id", "revenue_month"])
        frame["revenue"] = frame.groupby(
            ["stock_id", frame["revenue_month"].dt.year], sort=False
        )["revenue"].cumsum()
    elif revenue_basis != "monthly":
        raise ValueError("surp.revenue_basis 必須是 'monthly' 或 'cumulative'")

    wide = frame.pivot(index="revenue_month", columns="stock_id", values="revenue")
    full_months = pd.period_range(wide.index.min(), wide.index.max(), freq="M")
    if combine_jan_feb:
        # R3：1–2 月合併成一個 11 期年度網格；rolling/shift 以「期」為單位，
        # 因此 R3 同時把 yoy_lag_months 與 sigma_window 設為 11。
        full_months = full_months[full_months.month != 1]
    wide = wide.reindex(full_months)

    base = wide.shift(lag)
    valid_base = base.notna() & (base > 0) & (base >= base_floor)
    yoy = wide.div(base.where(valid_base)) - 1.0
    yoy = yoy.where(valid_base)

    expected = yoy.rolling(expectation_months, min_periods=expectation_months).mean().shift(1)
    sigma_exclude_jan_feb = bool(cfg.get("surp.sigma_exclude_jan_feb", False))
    if sigma_exclude_jan_feb:
        sigma_input = yoy.copy()
        sigma_input.loc[yoy.index.month.isin([1, 2]), :] = np.nan
        sigma_min_periods = max(sigma_window - 2, 1)
    else:
        sigma_input = yoy
        sigma_min_periods = sigma_window
    sigma = (
        sigma_input.rolling(sigma_window, min_periods=sigma_min_periods)
        .std(ddof=ddof)
        .shift(1)
    )
    surp_raw = (yoy - expected) / sigma.clip(lower=sigma_floor)

    known = _known_by_uniform_entry(frame, surp_raw, cfg)
    if known is not None:
        surp_raw = surp_raw.where(known)

    lower_q, upper_q = (float(value) for value in cfg.require("surp.winsor_quantiles"))
    surp = winsorize_by_month(surp_raw, (lower_q, upper_q), known)

    metrics = {
        "yoy": yoy,
        "expected_yoy": expected,
        "sigma_yoy": sigma,
        "surp_raw": surp_raw,
        "surp": surp,
    }
    result = frame.loc[:, ["stock_id", "revenue_month", "revenue", "announce_date"]]
    for name, values in metrics.items():
        result = result.merge(
            _wide_to_long(values, name),
            on=["stock_id", "revenue_month"],
            how="left",
        )

    result = result.sort_values(["stock_id", "revenue_month"]).reset_index(drop=True)
    result["revenue_month"] = pd.PeriodIndex(result["revenue_month"], freq="M").to_timestamp()
    return result.loc[:, list(_OUTPUT_COLUMNS)]


def _combine_jan_feb(frame: pd.DataFrame) -> pd.DataFrame:
    """將 1 月與 2 月營收合併為單一 2 月觀察（R3）。

    輸入：已轉為 PeriodIndex 的月營收長表。
    輸出：移除 1 月列，2 月列改為 Jan+Feb 合計；`announce_date` 取兩者較晚者。
    時點：合併營收只有在 2 月營收公告後才可得，因此訊號月維持 2 月，進場為 3 月 11 日後。
    """
    months = frame["revenue_month"].dt.month
    winter = frame.loc[months.isin([1, 2])].copy()
    rest = frame.loc[~months.isin([1, 2])].copy()
    if winter.empty:
        return frame
    winter["_year"] = winter["revenue_month"].dt.year
    combined = winter.groupby(["stock_id", "_year"], as_index=False).agg(
        revenue=("revenue", "sum"),
        announce_date=("announce_date", "max"),
    )
    combined["revenue_month"] = pd.to_datetime(
        combined["_year"].astype(str) + "-02-01"
    ).dt.to_period("M")
    combined = combined.drop(columns="_year")
    return pd.concat([rest, combined], ignore_index=True).sort_values(
        ["stock_id", "revenue_month"]
    ).reset_index(drop=True)


def _known_by_uniform_entry(
    frame: pd.DataFrame, surp_raw: pd.DataFrame, cfg: Config
) -> pd.DataFrame | None:
    """回傳統一 11 日進場下，各月營收是否已在進場前公告。

    - 主版本（conservative）統一次月 11 日進場；依法公告期限為次月 10 日。
    - `announce_date` 為空者視為已在期限內公告（Pilot 資料源沒有公告日）。
    - 若公告日晚於進場日（晚報／更正），該事件在該月不交易，且不納入縮尾橫斷面。
    - 實際公告日版本（actual）需要逐檔進場日，這裡先不套用；由 Stage 2 的 R5 處理。
    """
    if str(cfg.get("events.announcement_date_policy")) != "conservative":
        return None
    months = surp_raw.index
    cutoffs = pd.Series(
        (months + 1).to_timestamp() + pd.Timedelta(days=10),
        index=months,
    )
    announce = (
        frame.pivot(index="revenue_month", columns="stock_id", values="announce_date")
        .reindex(index=months, columns=surp_raw.columns)
    )
    return announce.isna() | announce.le(cutoffs, axis=0)


def winsorize_by_month(
    surp_raw: pd.DataFrame,
    quantiles: tuple[float, float],
    known: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """依月份橫斷面做縮尾；`known` 為 False 的股票不納入分位數計算。

    輸入：月份 × 股票的 SURP 矩陣、[下界, 上界]、可選的「進場前已公告」遮罩。
    輸出：縮尾後矩陣；`known` 為 False 的格子維持 NaN。
    """
    values = surp_raw.where(known) if known is not None else surp_raw
    lower = values.quantile(float(quantiles[0]), axis=1)
    upper = values.quantile(float(quantiles[1]), axis=1)
    return values.clip(lower=lower, upper=upper, axis=0)


def _wide_to_long(frame: pd.DataFrame, value_name: str) -> pd.DataFrame:
    """將月份 × 股票矩陣轉為長表（保留缺值格）。"""
    long = (
        frame.rename_axis(index="revenue_month", columns="stock_id")
        .reset_index()
        .melt(
            id_vars="revenue_month",
            var_name="stock_id",
            value_name=value_name,
        )
    )
    return long


def _require_columns(frame: pd.DataFrame, columns: tuple[str, ...]) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ValueError(f"月營收表缺少欄位：{', '.join(missing)}")
