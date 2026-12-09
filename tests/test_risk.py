"""Reduced Barra-style 風險模型單元測試。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.risk.exposures import industry_group_12
from src.risk.model import (
    attribution,
    bias_statistic,
    ewma_cov,
    fit_factor_model,
    ledoit_wolf_cov,
    portfolio_risk,
    risk_contributions,
)


def _panel() -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(7)
    months = pd.period_range("2020-01", periods=48, freq="M")
    stocks = [f"{index:04d}" for index in range(30)]
    rows = []
    for month in months:
        for index, stock in enumerate(stocks):
            rows.append(
                {
                    "date": month,
                    "stock_id": stock,
                    "market": 1.0,
                    "beta": rng.normal(0.0, 1.0),
                    "momentum": rng.normal(0.0, 1.0),
                    "resid_vol": rng.normal(0.0, 1.0),
                    "liquidity": rng.normal(0.0, 1.0),
                    "value": rng.normal(0.0, 1.0),
                    "size": rng.normal(0.0, 1.0),
                    "ind_A": 1.0 if index % 2 else 0.0,
                    "ind_B": 0.0 if index % 2 else 0.0,
                }
            )
    exposures = pd.DataFrame(rows)
    returns = pd.DataFrame(
        rng.normal(0.0, 0.03, size=(len(months), len(stocks))),
        index=months,
        columns=stocks,
    )
    return exposures, returns


def test_factor_model_and_risk_decomposition() -> None:
    exposures, returns = _panel()
    model = fit_factor_model(exposures, returns, min_obs=20)
    assert not model.factor_returns.empty
    assert set(model.factor_names) >= {"market", "beta", "momentum"}
    assert model.r2.mean() > 0
    assert np.all(np.linalg.eigvalsh(model.factor_cov.to_numpy()) >= -1e-10)

    latest = exposures.loc[exposures["date"] == exposures["date"].max()].set_index("stock_id")
    weights = pd.Series(1.0 / len(latest), index=latest.index)
    risk = portfolio_risk(weights, latest, model.factor_cov, model.specific_var)
    assert risk["total_vol"] > 0
    assert risk["total_vol"] >= risk["factor_vol"]
    assert risk["total_vol"] >= risk["specific_vol"]


def test_attribution_sums_to_fitted_return() -> None:
    exposures, returns = _panel()
    model = fit_factor_model(exposures, returns, min_obs=20)
    month = model.factor_returns.index[-1]
    latest = exposures.loc[exposures["date"] == month - 1].set_index("stock_id")
    weights = pd.Series(1.0 / len(latest), index=latest.index)
    contributions = attribution(
        weights,
        latest,
        model.factor_returns.loc[month],
        model.specific_returns.loc[month],
    )
    factors = [name for name in model.factor_returns.columns if name in latest.columns]
    fitted = float(
        weights.to_numpy()
        @ latest.loc[weights.index, factors].to_numpy()
        @ model.factor_returns.loc[month, factors].to_numpy()
    )
    specific = (weights * model.specific_returns.loc[month].reindex(weights.index)).sum()
    assert contributions.sum() == pytest.approx(fitted + specific, abs=1e-12)


def test_market_factor_is_cap_weighted_return() -> None:
    exposures, returns = _panel()
    market_cap = pd.DataFrame(
        np.arange(1, returns.shape[1] + 1, dtype=float)[None, :].repeat(len(returns), axis=0),
        index=returns.index,
        columns=returns.columns,
    )
    model = fit_factor_model(exposures, returns, market_cap, min_obs=20)
    month = model.factor_returns.index[0]
    cap = market_cap.loc[month]
    expected = float((cap / cap.sum()) @ returns.loc[month])
    assert model.factor_returns.loc[month, "market"] == pytest.approx(expected)


def test_industry_g12_splits_electronics() -> None:
    assert industry_group_12("半導體業") == "半導體"
    assert industry_group_12("電子零組件業") == "電子週邊"
    assert industry_group_12("光電業") == "光電通信"


def test_common_residual_adds_factor() -> None:
    exposures, returns = _panel()
    model = fit_factor_model(exposures, returns, min_obs=20, common_residual=True)
    assert "resid_common" in model.factor_names
    assert "resid_common" in model.factor_cov.index
    assert model.specific_var.notna().all()


def test_risk_contributions_sum_to_one() -> None:
    exposures, returns = _panel()
    model = fit_factor_model(exposures, returns, min_obs=20)
    latest = exposures.loc[exposures["date"] == exposures["date"].max()].set_index("stock_id")
    weights = pd.Series(1.0 / len(latest), index=latest.index)
    shares = risk_contributions(weights, latest, model.factor_cov, model.specific_var)
    assert shares.sum() == pytest.approx(1.0, abs=1e-12)
    assert "specific" in shares.index


def test_ewma_and_ledoit_wolf_are_positive_semidefinite() -> None:
    rng = np.random.default_rng(11)
    frame = pd.DataFrame(rng.normal(size=(60, 8)), columns=[f"S{i}" for i in range(8)])
    for covariance in (ewma_cov(frame), ledoit_wolf_cov(frame)):
        values = np.linalg.eigvalsh(covariance.to_numpy())
        assert np.all(values >= -1e-10)


def test_bias_statistic_interval_scales_with_months() -> None:
    realized = pd.Series(np.full(48, 0.01))
    predicted = pd.Series(np.full(48, 0.01))
    result = bias_statistic(realized, predicted)
    assert result["bias"] == pytest.approx(1.0)
    assert result["lower"] < 0.82
    assert result["upper"] > 1.18


def test_size_is_included_when_market_cap_available() -> None:
    exposures, returns = _panel()
    market_cap = pd.DataFrame(
        1e10,
        index=returns.index,
        columns=returns.columns,
    )
    model = fit_factor_model(exposures, returns, market_cap, min_obs=20)
    assert "size" in model.factor_names
    assert "size" not in model.dropped
    assert model.regression_ms >= 0
    assert model.covariance_ms >= 0
