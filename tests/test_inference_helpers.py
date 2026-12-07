"""IC、Rank IC、ICIR 與分組測試。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.inference.ic import cross_sectional_ic, ic_summary
from src.inference.quantiles import assign_quantile_groups


def _panel() -> pd.DataFrame:
    rows = []
    for period_index, period in enumerate(["2020-01", "2020-02", "2020-03"]):
        for value in range(1, 11):
            forward = value if period_index < 2 else -value
            rows.append(
                {
                    "stock_id": f"S{value:02d}",
                    "period": period,
                    "factor": float(value),
                    "forward_return": float(forward),
                }
            )
    return pd.DataFrame(rows)


def test_pearson_ic_per_period() -> None:
    ic = cross_sectional_ic(
        _panel(), "factor", "forward_return", period="period", min_names=5
    )
    assert ic.loc["2020-01"] == pytest.approx(1.0)
    assert ic.loc["2020-02"] == pytest.approx(1.0)
    assert ic.loc["2020-03"] == pytest.approx(-1.0)


def test_rank_ic_is_monotonic_invariant() -> None:
    panel = _panel()
    panel["factor"] = panel["factor"] ** 3
    ic = cross_sectional_ic(
        panel, "factor", "forward_return", period="period", method="spearman", min_names=5
    )
    assert ic.loc["2020-01"] == pytest.approx(1.0)
    assert ic.loc["2020-03"] == pytest.approx(-1.0)


def test_min_names_marks_nan() -> None:
    ic = cross_sectional_ic(
        _panel(), "factor", "forward_return", period="period", min_names=20
    )
    assert ic.isna().all()


def test_ic_summary() -> None:
    summary = ic_summary(pd.Series([1.0, -1.0, 0.5, np.nan]))
    assert summary["n_periods"] == 3
    assert summary["ic_mean"] == pytest.approx(1.0 / 6.0)
    assert summary["positive_rate"] == pytest.approx(2.0 / 3.0)
    assert summary["icir"] == pytest.approx(
        (1.0 / 6.0) / pd.Series([1.0, -1.0, 0.5]).std(ddof=1)
    )


def test_ic_summary_empty() -> None:
    summary = ic_summary(pd.Series([np.nan, np.nan]))
    assert summary["n_periods"] == 0
    assert np.isnan(summary["ic_mean"])


def test_quantile_groups_are_monotonic() -> None:
    panel = pd.DataFrame(
        {
            "stock_id": [f"S{i:02d}" for i in range(50)],
            "period": "2020-01",
            "factor": np.arange(50, dtype=float),
        }
    )
    result = assign_quantile_groups(panel, "factor", period="period", n_groups=5, min_names=20)

    assert result["group"].value_counts().to_dict() == {5.0: 10, 4.0: 10, 3.0: 10, 2.0: 10, 1.0: 10}
    assert result.loc[result["factor"].idxmax(), "group"] == 5.0
    assert result.loc[result["factor"].idxmin(), "group"] == 1.0


def test_quantile_groups_ties_are_deterministic() -> None:
    panel = pd.DataFrame(
        {
            "stock_id": [f"S{i:02d}" for i in range(40)],
            "period": "2020-01",
            "factor": 1.0,
        }
    )
    first = assign_quantile_groups(panel, "factor", period="period", n_groups=4, min_names=20)
    shuffled = panel.sample(frac=1.0, random_state=7)
    second = assign_quantile_groups(shuffled, "factor", period="period", n_groups=4, min_names=20)
    second = second.set_index("stock_id").loc[first["stock_id"]].reset_index()

    pd.testing.assert_series_equal(
        first["group"].reset_index(drop=True),
        second["group"].reset_index(drop=True),
        check_names=False,
    )


def test_quantile_insufficient_names_gives_nan() -> None:
    panel = pd.DataFrame(
        {
            "stock_id": [f"S{i}" for i in range(5)],
            "period": "2020-01",
            "factor": np.arange(5, dtype=float),
        }
    )
    result = assign_quantile_groups(panel, "factor", period="period", n_groups=5, min_names=20)
    assert result["group"].isna().all()


def test_invalid_n_groups() -> None:
    with pytest.raises(ValueError, match="n_groups"):
        assign_quantile_groups(pd.DataFrame(), "factor", period="period", n_groups=1)
