"""績效、IC、Fama-MacBeth 與雙重排序。"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests

from src.config import Config
from src.inference.ic import cross_sectional_ic, ic_summary


def performance_stats(returns: pd.Series, periods_per_year: int = 12) -> dict[str, float]:
    """由月報酬序列計算年化績效。"""
    series = pd.Series(returns).dropna().astype(float)
    if series.empty:
        return {key: np.nan for key in _PERF_KEYS}
    cumulative = (1.0 + series).cumprod()
    total = float(cumulative.iloc[-1] - 1.0)
    annualized = (
        float((1.0 + total) ** (periods_per_year / len(series)) - 1.0)
        if total > -1.0
        else np.nan
    )
    volatility = float(series.std(ddof=1) * np.sqrt(periods_per_year)) if len(series) > 1 else np.nan
    sharpe = (
        float(series.mean() / series.std(ddof=1) * np.sqrt(periods_per_year))
        if len(series) > 1 and series.std(ddof=1) > 0
        else np.nan
    )
    downside = series[series < 0]
    downside_vol = (
        float(downside.std(ddof=1) * np.sqrt(periods_per_year))
        if len(downside) > 1 and downside.std(ddof=1) > 0
        else np.nan
    )
    sortino = (
        float(series.mean() * periods_per_year / downside_vol)
        if downside_vol and np.isfinite(downside_vol)
        else np.nan
    )
    drawdown = cumulative / cumulative.cummax() - 1.0
    wins = series[series > 0]
    losses = series[series < 0]
    payoff = (
        float(wins.mean() / abs(losses.mean()))
        if len(wins) and len(losses) and losses.mean() != 0
        else np.nan
    )
    return {
        "n_months": float(len(series)),
        "total_return": total,
        "annualized_return": annualized,
        "annualized_vol": volatility,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": float(drawdown.min()),
        "hit_rate": float((series > 0).mean()),
        "payoff_ratio": payoff,
        "avg_month": float(series.mean()),
        "worst_month": float(series.min()),
        "best_month": float(series.max()),
        "t_stat": float(series.mean() / (series.std(ddof=1) / np.sqrt(len(series))))
        if len(series) > 1 and series.std(ddof=1) > 0
        else np.nan,
    }


_PERF_KEYS = (
    "n_months",
    "total_return",
    "annualized_return",
    "annualized_vol",
    "sharpe",
    "sortino",
    "max_drawdown",
    "hit_rate",
    "payoff_ratio",
    "avg_month",
    "worst_month",
    "best_month",
    "t_stat",
)


def alpha_beta(
    strategy: pd.Series, benchmark: pd.Series, periods_per_year: int = 12
) -> dict[str, float]:
    """策略對基準的月頻 alpha／beta（Newey-West lag 3）。"""
    frame = pd.concat(
        [pd.Series(strategy, name="strategy"), pd.Series(benchmark, name="benchmark")],
        axis=1,
    ).dropna()
    if len(frame) < 6:
        return {"alpha_annual": np.nan, "alpha_t": np.nan, "beta": np.nan, "r2": np.nan}
    design = sm.add_constant(frame["benchmark"].to_numpy())
    fit = sm.OLS(frame["strategy"].to_numpy(), design).fit(
        cov_type="HAC", cov_kwds={"maxlags": 3}
    )
    return {
        "alpha_annual": float(fit.params[0] * periods_per_year),
        "alpha_t": float(fit.tvalues[0]),
        "beta": float(fit.params[1]),
        "r2": float(fit.rsquared),
    }


def ic_table(
    panel: pd.DataFrame,
    factors: Iterable[str],
    return_col: str = "gross_return",
    period_col: str = "revenue_month",
    min_names: int = 20,
) -> pd.DataFrame:
    """計算各因子的 IC、Rank IC、ICIR 與 t 值。"""
    rows: list[dict[str, float | str]] = []
    for factor in factors:
        pearson = cross_sectional_ic(
            panel,
            factor=factor,
            forward_return=return_col,
            period=period_col,
            method="pearson",
            min_names=min_names,
        )
        spearman = cross_sectional_ic(
            panel,
            factor=factor,
            forward_return=return_col,
            period=period_col,
            method="spearman",
            min_names=min_names,
        )
        for label, series in (("IC", pearson), ("Rank IC", spearman)):
            summary = ic_summary(series)
            rows.append(
                {
                    "factor": factor,
                    "metric": label,
                    **summary,
                }
            )
    return pd.DataFrame(rows)


def fama_macbeth(
    panel: pd.DataFrame,
    return_col: str,
    factors: list[str],
    period_col: str = "revenue_month",
    min_names: int = 20,
    nw_lags: tuple[int, ...] = (0, 3, 6),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """逐月橫斷面 OLS，對係列做 Newey-West 推論。

    因子在每月橫斷面標準化；報酬在每月橫斷面做 1%／99% 縮尾以降低極端值影響。
    回傳 (summary, raw_coefficients)。
    """
    coefficient_rows: list[dict[str, float | pd.Timestamp]] = []
    for period, month in panel.groupby(period_col, sort=True):
        columns = [return_col, *factors]
        sample = month[columns].dropna()
        if len(sample) < max(min_names, len(factors) + 5):
            continue
        y = sample[return_col].astype(float)
        lower, upper = y.quantile([0.01, 0.99])
        y = y.clip(lower, upper)
        x = sample[factors].astype(float)
        x = (x - x.mean()) / x.std(ddof=0).replace(0.0, np.nan)
        valid = x.notna().all(axis=1)
        if valid.sum() < max(min_names, len(factors) + 5):
            continue
        design = sm.add_constant(x.loc[valid].to_numpy(), has_constant="add")
        fit = sm.OLS(y.loc[valid].to_numpy(), design).fit()
        row: dict[str, float | pd.Timestamp] = {period_col: period, "n": float(valid.sum())}
        row["const"] = float(fit.params[0])
        for index, factor in enumerate(factors, start=1):
            row[factor] = float(fit.params[index])
        coefficient_rows.append(row)

    raw = pd.DataFrame(coefficient_rows)
    if raw.empty:
        return pd.DataFrame(), raw

    summaries: list[dict[str, float | str]] = []
    for column in ["const", *factors]:
        series = raw[column].dropna()
        if series.empty:
            continue
        row: dict[str, float | str] = {
            "variable": column,
            "mean": float(series.mean()),
            "std": float(series.std(ddof=1)),
            "n_months": float(len(series)),
        }
        for lag in nw_lags:
            fit = sm.OLS(series.to_numpy(), np.ones((len(series), 1))).fit(
                cov_type="HAC", cov_kwds={"maxlags": lag}
            )
            row[f"t_lag{lag}"] = float(fit.tvalues[0])
            row[f"se_lag{lag}"] = float(fit.bse[0])
        summaries.append(row)
    return pd.DataFrame(summaries), raw


def double_sort(
    panel: pd.DataFrame,
    factor_col: str,
    chip_col: str,
    return_col: str = "gross_return",
    period_col: str = "revenue_month",
    n_groups: int = 3,
    min_names: int = 20,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """SURP × 籌碼雙重排序，回傳 (細格平均報酬, 樞紐矩陣)。"""
    rows: list[dict[str, object]] = []
    for period, month in panel.groupby(period_col, sort=True):
        sample = month[[factor_col, chip_col, return_col, "stock_id"]].dropna()
        if len(sample) < max(min_names, n_groups * n_groups):
            continue
        factor_groups = _quantile_labels(sample[factor_col], n_groups)
        chip_groups = _quantile_labels(sample[chip_col], n_groups)
        for factor_group in range(1, n_groups + 1):
            for chip_group in range(1, n_groups + 1):
                mask = (factor_groups == factor_group) & (chip_groups == chip_group)
                if not mask.any():
                    continue
                rows.append(
                    {
                        period_col: period,
                        "factor_group": factor_group,
                        "chip_group": chip_group,
                        "mean_return": float(sample.loc[mask, return_col].mean()),
                        "n": int(mask.sum()),
                    }
                )
    detail = pd.DataFrame(rows)
    if detail.empty:
        return detail, pd.DataFrame()
    matrix = detail.pivot_table(
        index="factor_group", columns="chip_group", values="mean_return", aggfunc="mean"
    )
    return detail, matrix


def _quantile_labels(values: pd.Series, n_groups: int) -> np.ndarray:
    ranks = values.rank(method="first")
    labels = pd.qcut(ranks, n_groups, labels=False) + 1
    return labels.to_numpy()


def environment_table(
    monthly: pd.DataFrame,
    cfg: Config,
    return_cols: tuple[str, ...] = ("long_short_net_50", "q5_net", "universe_net"),
) -> pd.DataFrame:
    """全樣本、樣本內外與 SPEC 指定環境的績效。"""
    sample = cfg.get("sample")
    periods: list[tuple[str, pd.Timestamp, pd.Timestamp]] = [
        ("全樣本", pd.Timestamp(sample["in_sample_start"]), pd.Timestamp(sample["out_sample_end"])),
        ("樣本內 2013–2019", pd.Timestamp(sample["in_sample_start"]), pd.Timestamp(sample["in_sample_end"])),
        ("樣本外 2020–2024", pd.Timestamp(sample["out_sample_start"]), pd.Timestamp(sample["out_sample_end"])),
    ]
    for _key, value in cfg.get("environments").items():
        periods.append(
            (str(value["label"]), pd.Timestamp(value["start"]), pd.Timestamp(value["end"]))
        )

    rows: list[dict[str, object]] = []
    for label, start, end in periods:
        subset = monthly.loc[
            (monthly["revenue_month"] >= start) & (monthly["revenue_month"] <= end)
        ]
        for column in return_cols:
            if column not in subset.columns:
                continue
            stats = performance_stats(subset[column])
            rows.append(
                {
                    "period": label,
                    "series": column,
                    "n_months": stats["n_months"],
                    "ann_return": stats["annualized_return"],
                    "ann_vol": stats["annualized_vol"],
                    "sharpe": stats["sharpe"],
                    "max_drawdown": stats["max_drawdown"],
                    "hit_rate": stats["hit_rate"],
                }
            )
    return pd.DataFrame(rows)


def multiple_testing_table(
    fm: pd.DataFrame,
    robustness: pd.DataFrame,
    *,
    fm_model: str = "SURP + controls",
    interaction_model: str = "Full + interactions",
    t_column: str = "t_lag3",
) -> pd.DataFrame:
    """對預先登記的因子與穩健性檢定做 Holm／BH 校正。

    家族一（factor）：SURP 主效果，以及外資／投信與交乘項的增量檢定。
    家族二（robustness）：已實作且非「無資訊量」的 R1、R2、R4、R6、R8。
    p 值以常態近似計算（雙尾）；Newey-West t 值來自月頻係數。
    """
    rows: list[dict[str, Any]] = []
    if fm is not None and not fm.empty:
        factor_specs = [
            ("SURP（+ controls）", fm_model, "surp"),
            ("外資 pre20", interaction_model, "foreign_pre20"),
            ("投信 pre20", interaction_model, "trust_pre20"),
            ("SURP × 外資", interaction_model, "surp_x_foreign"),
            ("SURP × 投信", interaction_model, "surp_x_trust"),
        ]
        for label, model, variable in factor_specs:
            match = fm.loc[(fm["model"] == model) & (fm["variable"] == variable)]
            if match.empty:
                continue
            record = match.iloc[0]
            t_value = record.get(t_column, record.get("t_lag0", np.nan))
            rows.append(
                {
                    "family": "factor",
                    "test": label,
                    "estimate": float(record.get("mean", np.nan)),
                    "estimate_type": "coefficient",
                    "t_stat": float(t_value),
                }
            )
    if robustness is not None and not robustness.empty:
        candidates = robustness.loc[
            robustness["version"].isin(["R1", "R2", "R4", "R6", "R8"])
            & (robustness["status"] == "ok")
        ]
        for record in candidates.itertuples(index=False):
            rows.append(
                {
                    "family": "robustness",
                    "test": f"{record.version}：{record.label}",
                    "estimate": float(record.ann_return),
                    "estimate_type": "annualized_return",
                    "t_stat": float(record.t_stat),
                }
            )
    table = pd.DataFrame(rows)
    if table.empty:
        return table
    table["p_value"] = [
        math.erfc(abs(value) / math.sqrt(2.0)) if np.isfinite(value) else np.nan
        for value in table["t_stat"]
    ]
    for _family, group in table.groupby("family", sort=False):
        valid = group["p_value"].dropna()
        if len(valid) < 2:
            table.loc[group.index, "holm_p"] = group["p_value"]
            table.loc[group.index, "bh_p"] = group["p_value"]
            continue
        holm = multipletests(valid.to_numpy(), alpha=0.05, method="holm")[1]
        bh = multipletests(valid.to_numpy(), alpha=0.05, method="fdr_bh")[1]
        table.loc[valid.index, "holm_p"] = holm
        table.loc[valid.index, "bh_p"] = bh
    table["holm_significant"] = table["holm_p"] < 0.05
    table["bh_significant"] = table["bh_p"] < 0.05
    table["n_tests"] = table.groupby("family")["test"].transform("count")
    return table


def concentration_table(
    contributions: pd.DataFrame, universe: pd.DataFrame
) -> dict[str, Any]:
    """Q5 毛報酬貢獻的個股與產業集中度。

    輸入：`q5_contributions`（revenue_month、stock_id、contribution）與宇宙清單
          （stock_id、name、industry）。貢獻為毛報酬，未扣交易成本。
    輸出：top stocks／industries、top5 佔比、絕對貢獻 HHI、月內最大個股佔比。
    """
    frame = contributions.merge(
        universe.loc[:, ["stock_id", "name", "industry"]],
        on="stock_id",
        how="left",
    )
    frame["name"] = frame["name"].fillna(frame["stock_id"])
    frame["industry"] = frame["industry"].fillna("未知")
    stock = (
        frame.groupby(["stock_id", "name", "industry"], dropna=False)["contribution"]
        .sum()
        .reset_index()
    )
    positive_total = float(stock.loc[stock["contribution"] > 0, "contribution"].sum())
    negative_total = float(stock.loc[stock["contribution"] < 0, "contribution"].sum())
    absolute_total = float(stock["contribution"].abs().sum())
    stock["abs_share"] = (
        stock["contribution"].abs() / absolute_total if absolute_total > 0 else np.nan
    )
    stock["positive_share"] = (
        stock["contribution"] / positive_total if positive_total > 0 else np.nan
    )
    stock = stock.sort_values("contribution", ascending=False)
    top_stocks = stock.head(10)
    top5_positive = float(top_stocks.head(5)["contribution"].clip(lower=0).sum())
    top5_abs = float(stock.nlargest(5, "abs_share")["abs_share"].sum())

    industry = (
        frame.groupby("industry", dropna=False)["contribution"].sum().reset_index()
    )
    industry["abs_share"] = (
        industry["contribution"].abs() / absolute_total if absolute_total > 0 else np.nan
    )
    industry = industry.sort_values("contribution", ascending=False)
    top_industries = industry.head(10)

    monthly = frame.groupby("revenue_month")["contribution"].apply(
        lambda values: (
            float(values.abs().max() / values.abs().sum())
            if values.abs().sum() > 0
            else np.nan
        )
    )
    return {
        "n_stocks": int(stock["stock_id"].nunique()),
        "n_industries": int(industry["industry"].nunique()),
        "positive_total": positive_total,
        "negative_total": negative_total,
        "top5_positive_share": (
            top5_positive / positive_total if positive_total > 0 else np.nan
        ),
        "top5_abs_share": top5_abs,
        "top3_industry_share": (
            float(top_industries.head(3)["contribution"].sum() / positive_total)
            if positive_total > 0
            else np.nan
        ),
        "hhi_abs": float((stock["abs_share"].dropna() ** 2).sum()),
        "avg_max_stock_share": float(monthly.mean()) if len(monthly) else np.nan,
        "max_month_stock_share": float(monthly.max()) if len(monthly) else np.nan,
        "top_stocks": _records(top_stocks),
        "top_industries": _records(top_industries),
    }


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """轉為可 JSON 序列化的 records。"""
    return [
        {key: (value.item() if isinstance(value, np.generic) else value) for key, value in row.items()}
        for row in frame.to_dict(orient="records")
    ]
