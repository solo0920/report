"""部位上限測試。"""

from __future__ import annotations

import pandas as pd
import pytest

from src.backtest.portfolio import cap_position_weights


def test_no_binding_cap_keeps_weights() -> None:
    weights = pd.Series({"A": 0.6, "B": 0.4})
    adv = pd.Series({"A": 1e12, "B": 1e12})
    result = cap_position_weights(weights, adv, portfolio_value_twd=1e8, cap_pct_of_adv=0.05)
    pd.testing.assert_series_equal(result, weights)


def test_one_cap_binding_redistributes() -> None:
    weights = pd.Series({"A": 1 / 3, "B": 1 / 3, "C": 1 / 3})
    adv = pd.Series({"A": 100_000.0, "B": 10_000_000.0, "C": 10_000_000.0})
    result = cap_position_weights(
        weights, adv, portfolio_value_twd=1_000_000.0, cap_pct_of_adv=0.05
    )

    assert result["A"] == pytest.approx(0.005)
    assert result["B"] == pytest.approx(0.4975)
    assert result["C"] == pytest.approx(0.4975)
    assert result.sum() == pytest.approx(1.0)


def test_all_caps_binding_leaves_cash() -> None:
    weights = pd.Series({"A": 0.5, "B": 0.5})
    adv = pd.Series({"A": 100_000.0, "B": 100_000.0})
    result = cap_position_weights(
        weights, adv, portfolio_value_twd=1_000_000.0, cap_pct_of_adv=0.05
    )

    assert result["A"] == pytest.approx(0.005)
    assert result["B"] == pytest.approx(0.005)
    assert result.sum() == pytest.approx(0.01)


def test_under_invested_weights_unchanged() -> None:
    weights = pd.Series({"A": 0.3, "B": 0.3})
    adv = pd.Series({"A": 1e12, "B": 1e12})
    result = cap_position_weights(weights, adv, portfolio_value_twd=1e8, cap_pct_of_adv=0.05)
    pd.testing.assert_series_equal(result, weights)


def test_missing_adv_raises() -> None:
    with pytest.raises(ValueError, match="adv_twd"):
        cap_position_weights(
            pd.Series({"A": 1.0}),
            pd.Series({"B": 1e9}),
            portfolio_value_twd=1e6,
            cap_pct_of_adv=0.05,
        )


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="正數"):
        cap_position_weights(pd.Series({"A": 1.0}), pd.Series({"A": 1e9}), 0, 0.05)
    with pytest.raises(ValueError, match="負值"):
        cap_position_weights(pd.Series({"A": -0.1}), pd.Series({"A": 1e9}), 1e6, 0.05)
