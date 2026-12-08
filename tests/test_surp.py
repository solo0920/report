"""SURP 公式、缺月對齊、基期過濾、縮尾與 point-in-time 測試。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.config import Config
from src.signals.surp import compute_surp, winsorize_by_month


def test_yoy_expectation_and_sigma(make_revenue, surp_config: Config) -> None:
    revenues_2019 = [100.0] * 12
    revenues_2020 = [110.0 + 10.0 * i for i in range(12)]
    revenues_2021 = [revenues_2020[i] * (1.0 + 0.05 * (i + 1)) for i in range(12)]
    frame = make_revenue("1101", "2019-01", revenues_2019 + revenues_2020 + revenues_2021)

    result = compute_surp(frame, surp_config).set_index("revenue_month")

    april = result.loc[pd.Timestamp("2021-04-01")]
    # 2021 年 YoY 為 5%..60%，2021-04 = 20%；期望值 = (5%+10%+15%)/3 = 10%
    assert april["yoy"] == pytest.approx(0.20)
    assert april["expected_yoy"] == pytest.approx(0.10)

    prior_yoy = np.array(
        [0.10 * m for m in range(4, 13)] + [0.05, 0.10, 0.15],
        dtype=float,
    )
    expected_sigma = float(np.std(prior_yoy, ddof=1))
    assert april["sigma_yoy"] == pytest.approx(expected_sigma)
    assert april["surp_raw"] == pytest.approx(0.10 / expected_sigma)
    assert april["surp"] == pytest.approx(april["surp_raw"])

    january = result.loc[pd.Timestamp("2021-01-01")]
    assert january["expected_yoy"] == pytest.approx(1.10)  # 100%, 110%, 120%


def test_combine_jan_feb_uses_11_period_grid(make_revenue, config_factory) -> None:
    revenues_2019 = [100.0 + i for i in range(12)]
    revenues_2020 = [200.0 + i for i in range(12)]
    revenues_2021 = [300.0 + i for i in range(12)]
    frame = make_revenue(
        "1101",
        "2019-01",
        revenues_2019 + revenues_2020 + revenues_2021,
    )
    cfg = config_factory(
        {
            "surp.combine_jan_feb": True,
            "surp.yoy_lag_months": 11,
            "surp.sigma_window": 11,
            "surp.sigma_floor": 0.001,
            "surp.min_base_revenue_twd": 0.0,
        }
    )
    result = compute_surp(frame, cfg).set_index("revenue_month")

    assert not (result.index.month == 1).any()
    february = result.loc[pd.Timestamp("2021-02-01")]
    assert february["revenue"] == pytest.approx(300.0 + 301.0)
    expected_yoy = (300.0 + 301.0) / (200.0 + 201.0) - 1.0
    assert february["yoy"] == pytest.approx(expected_yoy)
    march = result.loc[pd.Timestamp("2021-03-01")]
    assert march["yoy"] == pytest.approx(302.0 / 202.0 - 1.0)


def test_yoy_uses_calendar_lag_not_row_shift(make_revenue, surp_config: Config) -> None:
    revenues_2019 = [100.0] * 12
    revenues_2020 = [
        100.0,
        110.0,
        120.0,
        130.0,
        140.0,
        150.0,
        160.0,
        170.0,
        180.0,
        190.0,
        200.0,
        210.0,
    ]
    # 缺 2020-06，因此 2021-03 的正確基期是 2020-03（不是 row shift 12 的 2020-02）
    year_2020 = make_revenue("1101", "2020-01", revenues_2020)
    year_2020 = year_2020.loc[year_2020["revenue_month"] != pd.Timestamp("2020-06-01")]
    frame = pd.concat(
        [
            make_revenue("1101", "2019-01", revenues_2019),
            year_2020,
            make_revenue("1101", "2021-01", [100.0, 110.0, 180.0]),
        ],
        ignore_index=True,
    )

    result = compute_surp(frame, surp_config).set_index("revenue_month")
    march = result.loc[pd.Timestamp("2021-03-01")]
    assert march["yoy"] == pytest.approx(180.0 / 120.0 - 1.0)
    assert pd.Timestamp("2020-06-01") not in result.index


def test_empty_input_preserves_schema(surp_config: Config) -> None:
    empty = pd.DataFrame(
        {
            "stock_id": pd.Series(dtype="string"),
            "revenue_month": pd.Series(dtype="datetime64[ns]"),
            "revenue": pd.Series(dtype="float64"),
            "announce_date": pd.Series(dtype="datetime64[ns]"),
        }
    )
    result = compute_surp(empty, surp_config)
    assert list(result.columns) == [
        "stock_id",
        "revenue_month",
        "revenue",
        "announce_date",
        "yoy",
        "expected_yoy",
        "sigma_yoy",
        "surp_raw",
        "surp",
    ]
    assert result.empty


def test_base_revenue_filters(make_revenue, config_factory) -> None:
    cfg = config_factory(
        {"surp.sigma_floor": 0.001, "surp.min_base_revenue_twd": 50.0}
    )
    frame = pd.concat(
        [
            make_revenue("ZERO", "2019-01", [0.0] + [100.0] * 12),
            make_revenue("NEG", "2019-01", [-5.0] + [100.0] * 12),
            make_revenue("LOW", "2019-01", [40.0] + [100.0] * 12),
            make_revenue("OK", "2019-01", [60.0] + [100.0] * 12),
        ],
        ignore_index=True,
    )

    result = compute_surp(frame, cfg)
    january = result.loc[result["revenue_month"] == pd.Timestamp("2020-01-01")].set_index(
        "stock_id"
    )
    assert np.isnan(january.loc["ZERO", "yoy"])
    assert np.isnan(january.loc["NEG", "yoy"])
    assert np.isnan(january.loc["LOW", "yoy"])
    assert january.loc["OK", "yoy"] == pytest.approx(100.0 / 60.0 - 1.0)


def test_winsorization_is_cross_sectional(make_revenue, surp_config: Config) -> None:
    growth_rates = np.linspace(0.01, 0.20, 30)
    months = np.arange(36)
    frames = []
    for index, growth in enumerate(growth_rates):
        revenues = (
            100.0
            * (1.0 + growth) ** months
            * (1.0 + 0.05 * np.sin(2.0 * np.pi * months / 12.0))
        )
        frames.append(make_revenue(f"S{index:02d}", "2019-01", revenues.tolist()))
    outlier = 100.0 * 1.6**months
    frames.append(make_revenue("OUTLIER", "2019-01", outlier.tolist()))

    result = compute_surp(pd.concat(frames, ignore_index=True), surp_config)

    for _, group in result.groupby("revenue_month", observed=True):
        valid = group["surp_raw"].dropna()
        if len(valid) < 2:
            continue
        lower, upper = valid.quantile([0.01, 0.99])
        assert group["surp"].max() <= upper + 1e-12
        assert group["surp"].min() >= lower - 1e-12
    assert (result["surp"].abs() < result["surp_raw"].abs()).any()


def test_future_revenue_does_not_change_past(make_revenue, surp_config: Config) -> None:
    frame = pd.concat(
        [
            make_revenue("A", "2019-01", [100.0 + i for i in range(30)]),
            make_revenue("B", "2019-01", [200.0 + 2.0 * i for i in range(30)]),
        ],
        ignore_index=True,
    )
    before = compute_surp(frame, surp_config)

    modified = frame.copy()
    mask = (modified["stock_id"] == "A") & (
        modified["revenue_month"] == pd.Timestamp("2021-06-01")
    )
    modified.loc[mask, "revenue"] = modified.loc[mask, "revenue"] * 10.0
    after = compute_surp(modified, surp_config)

    cutoff = pd.Timestamp("2021-06-01")
    pd.testing.assert_frame_equal(
        before.loc[before["revenue_month"] < cutoff].reset_index(drop=True),
        after.loc[after["revenue_month"] < cutoff].reset_index(drop=True),
    )


def test_sigma_floor_applies(make_revenue, config_factory) -> None:
    cfg = config_factory(
        {"surp.sigma_floor": 0.25, "surp.min_base_revenue_twd": 0.0}
    )
    # 2019–2020 營收持平（YoY = 0）→ σ = 0；2021-01 起營收跳升
    revenues = [100.0] * 24 + [110.0, 120.0] + [130.0] * 10
    frame = make_revenue("A", "2019-01", revenues)
    result = compute_surp(frame, cfg)
    first = result.loc[result["surp_raw"].notna()].iloc[0]
    assert first["revenue_month"] == pd.Timestamp("2021-01-01")
    expected = (first["yoy"] - first["expected_yoy"]) / 0.25
    assert first["surp_raw"] == pytest.approx(expected)
    assert first["surp_raw"] == pytest.approx(0.10 / 0.25)


def test_cumulative_revenue_basis(make_revenue, config_factory) -> None:
    cfg = config_factory(
        {
            "surp.sigma_floor": 0.001,
            "surp.min_base_revenue_twd": 0.0,
            "surp.revenue_basis": "cumulative",
        }
    )
    frame = make_revenue(
        "A",
        "2019-01",
        [100.0 + i for i in range(12)] + [120.0 + i for i in range(12)],
    )
    result = compute_surp(frame, cfg).set_index("revenue_month")
    february = result.loc[pd.Timestamp("2020-02-01")]
    assert february["yoy"] == pytest.approx((120.0 + 121.0) / (100.0 + 101.0) - 1.0)


def test_pit_winsorization_excludes_late_announcements() -> None:
    values = pd.DataFrame(
        [[float(i) for i in range(9)] + [10_000.0]],
        index=pd.period_range("2021-01", periods=1, freq="M"),
        columns=[f"S{i:02d}" for i in range(10)],
    )
    known = pd.DataFrame(
        [[True] * 9 + [False]],
        index=values.index,
        columns=values.columns,
    )
    clipped = winsorize_by_month(values, (0.01, 0.99), known)
    assert np.isnan(clipped.iloc[0, -1])
    reference = winsorize_by_month(values.iloc[:, :9], (0.01, 0.99))
    pd.testing.assert_series_equal(
        clipped.iloc[0, :9], reference.iloc[0, :],
        check_names=False,
    )


def test_late_revenue_does_not_change_other_stocks_winsorization(make_revenue, surp_config: Config) -> None:
    rows = []
    months = np.arange(36)
    for stock in range(20):
        growth = 0.02 + 0.01 * stock
        revenues = (
            100.0
            * (1.0 + growth) ** months
            * (1.0 + 0.04 * np.sin(2.0 * np.pi * months / 12.0))
        )
        rows.append(make_revenue(f"A{stock:02d}", "2019-01", revenues.tolist()))
    b_revenues = (
        100.0
        * (1.0 + 0.1) ** months
        * (1.0 + 0.04 * np.sin(2.0 * np.pi * months / 12.0))
    )
    b = make_revenue("B", "2019-01", b_revenues.tolist())
    b.loc[b["revenue_month"] == pd.Timestamp("2021-06-01"), "announce_date"] = pd.Timestamp(
        "2021-07-20"
    )
    full = pd.concat([*rows, b], ignore_index=True)

    before = compute_surp(full, surp_config)
    modified = full.copy()
    late_mask = (modified["stock_id"] == "B") & (
        modified["revenue_month"] == pd.Timestamp("2021-06-01")
    )
    modified.loc[late_mask, "revenue"] = modified.loc[late_mask, "revenue"] * 10.0
    after = compute_surp(modified, surp_config)

    target = (pd.Timestamp("2021-06-01"),)
    before_a = before.loc[
        (before["stock_id"] != "B") & before["revenue_month"].isin(target), ["stock_id", "surp"]
    ].reset_index(drop=True)
    after_a = after.loc[
        (after["stock_id"] != "B") & after["revenue_month"].isin(target), ["stock_id", "surp"]
    ].reset_index(drop=True)
    pd.testing.assert_frame_equal(before_a, after_a)

    b_row = after.loc[(after["stock_id"] == "B") & after["revenue_month"].isin(target)]
    assert len(b_row) == 1
    assert pd.isna(b_row["surp"].iloc[0])
