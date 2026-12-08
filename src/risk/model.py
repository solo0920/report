"""Reduced Barra-style 橫斷面因子模型與風險預測。"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.risk.exposures import STYLE_FACTORS


@dataclass
class FactorModel:
    factor_returns: pd.DataFrame
    specific_returns: pd.DataFrame
    factor_cov: pd.DataFrame
    specific_var: pd.Series
    factor_names: list[str]
    r2: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    n_obs: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    dropped: tuple[str, ...] = ()


def _as_period(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.copy()
    if isinstance(data.index, pd.PeriodIndex):
        data.index = data.index.asfreq("M")
    else:
        data.index = pd.to_datetime(data.index).to_period("M")
    return data


def _stack(frame: pd.DataFrame, name: str) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(columns=["date", "stock_id", name])
    return frame.rename_axis(index="date", columns="stock_id").stack().rename(name).reset_index()


def _drop_low_coverage(frame: pd.DataFrame, threshold: float = 0.5) -> pd.DataFrame:
    if frame.empty:
        return frame
    coverage = frame.notna().mean()
    return frame.loc[:, coverage >= threshold]


def _design_columns(panel: pd.DataFrame) -> list[str]:
    styles = [name for name in STYLE_FACTORS if name in panel.columns]
    industries = [name for name in panel.columns if name.startswith("ind_")]
    # 其他產業作為 baseline，避免與市場常數完全共線。
    baseline = "ind_其他"
    industries = [name for name in industries if name != baseline]
    return ["market", *styles, *industries]


def factor_panel(
    exposures: pd.DataFrame,
    returns: pd.DataFrame,
    market_cap: pd.DataFrame | None = None,
) -> pd.DataFrame:
    monthly = _as_period(returns)
    panel = exposures.copy()
    if isinstance(panel["date"].dtype, pd.PeriodDtype):
        panel["date"] = panel["date"].dt.asfreq("M")
    else:
        panel["date"] = pd.to_datetime(panel["date"]).dt.to_period("M")
    ret = _stack(monthly, "ret")
    panel = panel.merge(ret, on=["date", "stock_id"], how="inner")
    if market_cap is not None and not market_cap.empty:
        mcap = _stack(_as_period(market_cap), "market_cap")
        panel = panel.merge(mcap, on=["date", "stock_id"], how="left")
    else:
        panel["market_cap"] = np.nan
    return panel


def fit_factor_model(
    exposures: pd.DataFrame,
    returns: pd.DataFrame,
    market_cap: pd.DataFrame | None = None,
    *,
    min_obs: int = 30,
    halflife: float = 12.0,
) -> FactorModel:
    """逐月橫斷面回歸；預設 sqrt(市值) 加權，缺少市值時用等權。"""
    panel = factor_panel(exposures, returns, market_cap)
    panel = _drop_low_coverage(panel, threshold=0.35)
    factor_names = _design_columns(panel)
    # Size 覆蓋不足時直接移除，避免整個面板被 drop。
    if "size" in factor_names and panel["size"].notna().mean() < 0.35:
        factor_names.remove("size")
    for name in ("value", "momentum", "beta", "resid_vol", "liquidity"):
        if name in factor_names and panel[name].notna().mean() < 0.2:
            factor_names.remove(name)
    needed = ["market", *[name for name in factor_names if name != "market"], "ret"]
    panel = panel.dropna(subset=needed)
    factor_returns: dict[pd.Period, pd.Series] = {}
    specific_returns: dict[pd.Period, pd.Series] = {}
    r2: dict[pd.Period, float] = {}
    n_obs: dict[pd.Period, int] = {}
    for date, group in panel.groupby("date", sort=True):
        if len(group) < min_obs:
            continue
        matrix = group.loc[:, factor_names].to_numpy(dtype=float)
        target = group["ret"].to_numpy(dtype=float)
        weights = _weights(group)
        weighted = matrix * weights[:, None]
        lhs = matrix.T @ weighted
        rhs = weighted.T @ target
        try:
            coef = np.linalg.solve(lhs, rhs)
        except np.linalg.LinAlgError:
            coef = np.linalg.pinv(lhs) @ rhs
        fitted = matrix @ coef
        residual = target - fitted
        total = float(np.sum(weights * (target - np.average(target, weights=weights)) ** 2))
        sse = float(np.sum(weights * residual**2))
        factor_returns[date] = pd.Series(coef, index=factor_names)
        specific_returns[date] = pd.Series(residual, index=group["stock_id"].to_numpy())
        r2[date] = 1.0 - sse / total if total > 0 else np.nan
        n_obs[date] = len(group)

    if not factor_returns:
        raise ValueError("沒有足夠的橫斷面可估計因子模型")
    factors = pd.DataFrame(factor_returns).T.sort_index()
    specific = pd.DataFrame(specific_returns).T.sort_index()
    covariance = ewma_cov(factors, halflife=halflife)
    specific_var = (
        specific.pow(2).ewm(halflife=halflife, ignore_na=True).mean().iloc[-1]
        if len(specific) > 1
        else specific.var(axis=0, ddof=1)
    )
    specific_var = specific_var.reindex(specific.columns)
    specific_var = specific_var.fillna(specific_var.median())
    return FactorModel(
        factor_returns=factors,
        specific_returns=specific,
        factor_cov=covariance,
        specific_var=specific_var,
        factor_names=factor_names,
        r2=pd.Series(r2).sort_index(),
        n_obs=pd.Series(n_obs).sort_index(),
        dropped=tuple(name for name in STYLE_FACTORS if name not in factor_names),
    )


def _weights(group: pd.DataFrame) -> np.ndarray:
    if "market_cap" in group and group["market_cap"].notna().mean() > 0.8:
        values = np.sqrt(group["market_cap"].clip(lower=0).fillna(group["market_cap"].median()))
        total = float(values.sum())
        if total > 0:
            return (values / total).to_numpy(dtype=float)
    return np.full(len(group), 1.0 / len(group), dtype=float)


def ewma_cov(frame: pd.DataFrame, *, halflife: float = 12.0) -> pd.DataFrame:
    """指數加權共變異數，最後做半正定修正。"""
    data = frame.dropna(how="all")
    if len(data) < 2:
        return pd.DataFrame(np.eye(frame.shape[1]), index=frame.columns, columns=frame.columns)
    ages = np.arange(len(data) - 1, -1, -1, dtype=float)
    weights = np.power(0.5, ages / max(halflife, 1.0))
    weights = weights / weights.sum()
    mean = data.mul(weights, axis=0).sum()
    centered = data - mean
    covariance = centered.mul(weights, axis=0).T @ centered
    covariance = (covariance + covariance.T) / 2.0
    values, vectors = np.linalg.eigh(covariance.to_numpy(dtype=float))
    values = np.clip(values, 1e-12, None)
    repaired = vectors @ np.diag(values) @ vectors.T
    return pd.DataFrame(repaired, index=frame.columns, columns=frame.columns)


def ledoit_wolf_cov(frame: pd.DataFrame) -> pd.DataFrame:
    """Ledoit-Wolf 收縮共變異數（sklearn 實作，風險預測基準）。"""
    from sklearn.covariance import LedoitWolf

    data = frame.dropna(how="any")
    if len(data) < 2 or data.shape[1] < 2:
        return frame.cov()
    estimator = LedoitWolf().fit(data.to_numpy(dtype=float))
    covariance = estimator.covariance_
    return pd.DataFrame(covariance, index=frame.columns, columns=frame.columns)


def portfolio_risk(
    weights: pd.Series,
    exposures: pd.DataFrame,
    factor_cov: pd.DataFrame,
    specific_var: pd.Series,
) -> dict[str, float]:
    """組合風險分解；exposures 為 stock_id × 因子曝露。"""
    stocks = weights.index.intersection(exposures.index).intersection(specific_var.index)
    w = weights.reindex(stocks).fillna(0.0).to_numpy(dtype=float)
    factors = [name for name in factor_cov.index if name in exposures.columns]
    matrix = exposures.loc[stocks, factors].fillna(0.0).to_numpy(dtype=float)
    covariance = factor_cov.loc[factors, factors].to_numpy(dtype=float)
    factor_variance = float(w @ matrix @ covariance @ matrix.T @ w)
    specific = float(np.sum((w**2) * specific_var.reindex(stocks).fillna(0.0).to_numpy()))
    total = max(factor_variance + specific, 0.0)
    return {
        "total_vol": float(np.sqrt(total)),
        "factor_vol": float(np.sqrt(max(factor_variance, 0.0))),
        "specific_vol": float(np.sqrt(max(specific, 0.0))),
    }


def attribution(
    weights: pd.Series,
    exposures: pd.DataFrame,
    factor_return: pd.Series,
    specific_return: pd.Series,
) -> pd.Series:
    """因子與個股貢獻；weights 與曝露對齊後加總應等於組合報酬。"""
    stocks = weights.index.intersection(exposures.index).intersection(specific_return.index)
    w = weights.reindex(stocks).fillna(0.0)
    matrix = exposures.loc[stocks].fillna(0.0)
    factors = [name for name in factor_return.index if name in matrix.columns]
    contributions = {}
    for name in factors:
        contributions[name] = float((w * matrix[name]).sum() * factor_return[name])
    contributions["specific"] = float((w * specific_return.reindex(stocks).fillna(0.0)).sum())
    return pd.Series(contributions, dtype=float)


def bias_statistic(realized: pd.Series, predicted_vol: pd.Series) -> dict[str, float]:
    """月頻 standardized return 的 bias statistic 與近似 95% 區間。"""
    aligned = pd.concat([realized, predicted_vol], axis=1).dropna()
    if aligned.empty:
        return {"bias": float("nan"), "lower": float("nan"), "upper": float("nan"), "months": 0}
    z = aligned.iloc[:, 0] / aligned.iloc[:, 1].replace(0, np.nan)
    z = z.dropna()
    if z.empty:
        return {"bias": float("nan"), "lower": float("nan"), "upper": float("nan"), "months": 0}
    bias = float(np.sqrt(np.mean(z**2)))
    half = 1.96 / np.sqrt(2.0 * len(z))
    return {
        "bias": bias,
        "lower": max(0.0, 1.0 - half),
        "upper": 1.0 + half,
        "months": int(len(z)),
    }
