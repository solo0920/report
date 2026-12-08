"""設定檔測試：規格值、未決參數、穩健性版本不可擴充。"""

from __future__ import annotations

import pytest

from src.config import (
    PROJECT_ROOT,
    Config,
    ConfigError,
    ConfigMissingValue,
    load_config,
)


def test_main_config_matches_spec(base_config: Config) -> None:
    assert base_config.get("surp.yoy_lag_months") == 12
    assert base_config.get("surp.expectation_months") == 3
    assert base_config.get("surp.sigma_window") == 12
    assert base_config.get("surp.winsor_quantiles") == [0.01, 0.99]
    assert base_config.get("surp.sigma_floor") == 0.10
    assert base_config.get("surp.min_base_revenue_twd") == 50_000_000
    assert base_config.get("events.announcement_date_policy") == "conservative"
    assert base_config.get("liquidity.min_adv_twd") == 30_000_000
    assert base_config.get("sample.in_sample_start") == "2013-01-01"
    assert base_config.get("sample.in_sample_end") == "2019-12-31"
    assert base_config.get("sample.out_sample_start") == "2020-01-01"
    assert base_config.get("backtest.holding_days") == 20
    assert base_config.get("backtest.holding_policy") == "next_rebalance"
    assert base_config.get("backtest.weighting") == "equal"
    assert base_config.get("liquidity.adv_window_days") == 60
    assert base_config.get("liquidity.position_cap_pct_of_adv") == 0.05
    assert base_config.get("events.entry") == "next_trading_day_open"
    assert base_config.get("chips.pre_windows_trading_days") == {"pre20": 20, "pre5": 5}
    assert base_config.get("inference.newey_west_lags") == [0, 3, 6]
    assert list(base_config.get("robustness")) == [f"R{i}" for i in range(1, 9)]


@pytest.mark.parametrize(
    "key,expected",
    [
        ("surp.sigma_floor", 0.10),
        ("surp.min_base_revenue_twd", 50_000_000),
        ("liquidity.min_adv_twd", 30_000_000),
    ],
)
def test_decided_parameters_have_values(base_config: Config, key: str, expected: float) -> None:
    assert base_config.require(key) == expected


def test_admin_allowlist_defaults_to_owner(base_config: Config) -> None:
    """v3.1：本機完整資料只允許管理者帳號；預設只有 solo4study@gmail.com。"""
    assert base_config.get("auth.admin_emails") == ["solo4study@gmail.com"]


def test_missing_value_still_raises(base_config: Config) -> None:
    with pytest.raises(ConfigMissingValue):
        base_config.with_overrides({"surp.sigma_floor": None}).require("surp.sigma_floor")


def test_get_missing_key_raises(base_config: Config) -> None:
    with pytest.raises(ConfigError):
        base_config.get("surp.does_not_exist")


def test_with_overrides_is_immutable(base_config: Config) -> None:
    overridden = base_config.with_overrides({"surp.sigma_floor": 0.01})
    assert overridden.get("surp.sigma_floor") == 0.01
    assert base_config.require("surp.sigma_floor") == 0.10


def test_robustness_cannot_be_extended(base_config: Config) -> None:
    raw = base_config.raw
    raw["robustness"]["R9"] = {"expectation_months": 24}
    with pytest.raises(ConfigError, match="R1–R8"):
        Config(raw)


def test_robustness_cannot_be_reduced(base_config: Config) -> None:
    raw = base_config.raw
    del raw["robustness"]["R8"]
    with pytest.raises(ConfigError, match="R1–R8"):
        Config(raw)


def test_invalid_winsor_bounds(base_config: Config) -> None:
    raw = base_config.raw
    raw["surp"]["winsor_quantiles"] = [0.95, 0.05]
    with pytest.raises(ConfigError):
        Config(raw)


def test_survivorship_guard(base_config: Config) -> None:
    raw = base_config.raw
    raw["universe"]["include_delisted"] = False
    with pytest.raises(ConfigError, match="include_delisted"):
        Config(raw)


def test_limit_up_entry_guard(base_config: Config) -> None:
    raw = base_config.raw
    raw["events"]["skip_if_open_limit_up"] = False
    with pytest.raises(ConfigError, match="skip_if_open_limit_up"):
        Config(raw)


def test_invalid_fee_discount(base_config: Config) -> None:
    raw = base_config.raw
    raw["costs"]["fee_discount"] = 0.0
    with pytest.raises(ConfigError, match="fee_discount"):
        Config(raw)


def test_invalid_revenue_basis(base_config: Config) -> None:
    raw = base_config.raw
    raw["surp"]["revenue_basis"] = "quarterly"
    with pytest.raises(ConfigError, match="revenue_basis"):
        Config(raw)


def test_resolve_path_is_under_project_root(base_config: Config) -> None:
    assert base_config.resolve_path("paths.clean_dir") == PROJECT_ROOT / "data" / "clean"


def test_default_config_loads() -> None:
    assert load_config().get("project.seed") == 42
