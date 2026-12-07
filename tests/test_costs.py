"""交易成本模型測試。"""

from __future__ import annotations

import pytest

from src.backtest.costs import adv_slippage_bps, slippage_bps, trade_cost
from src.config import Config, ConfigError, ConfigMissingValue

TIERS = [
    {"max_market_cap_twd": 5_000_000_000, "bps": 20.0},
    {"max_market_cap_twd": None, "bps": 10.0},
]


@pytest.fixture
def cost_config(config_factory) -> Config:
    return config_factory(
        {
            "costs.fee_discount": 1.0,
            "costs.min_fee_twd": 0.0,
            "costs.slippage.tiers": TIERS,
        }
    )


def test_buy_cost(cost_config: Config) -> None:
    # 手續費 100,000 × 0.1425% = 142.5；滑價 20 bps = 200；買進無證交稅
    assert trade_cost(
        100_000, is_buy=True, market_cap_twd=1_000_000_000, cfg=cost_config
    ) == pytest.approx(342.5)


def test_sell_cost_includes_tax(cost_config: Config) -> None:
    # 142.5 + 證交稅 300 + 滑價 200
    assert trade_cost(
        100_000, is_buy=False, market_cap_twd=1_000_000_000, cfg=cost_config
    ) == pytest.approx(642.5)


def test_slippage_tier_boundary(cost_config: Config) -> None:
    assert slippage_bps(5_000_000_000, cost_config) == 20.0
    assert slippage_bps(5_000_000_001, cost_config) == 10.0


def test_minimum_fee(base_config: Config) -> None:
    cfg = base_config.with_overrides(
        {"costs.min_fee_twd": 20.0, "costs.slippage.tiers": TIERS}
    )
    # 1,000 × 0.1425% × 0.6 = 0.855，套用最低手續費 20；滑價 20 bps = 2
    assert trade_cost(1_000, is_buy=True, market_cap_twd=1_000_000_000, cfg=cfg) == pytest.approx(
        22.0
    )


def test_zero_value_costs_nothing(base_config: Config) -> None:
    assert trade_cost(0.0, is_buy=True, market_cap_twd=1e12, cfg=base_config) == 0.0


def test_negative_value_raises(cost_config: Config) -> None:
    with pytest.raises(ValueError, match="不可為負"):
        trade_cost(-1.0, is_buy=True, market_cap_twd=1e9, cfg=cost_config)


def test_missing_tiers_raises(base_config: Config) -> None:
    with pytest.raises(ConfigMissingValue):
        slippage_bps(1_000_000_000, base_config)


def test_uncovered_market_cap_raises(config_factory) -> None:
    cfg = config_factory(
        {"costs.slippage.tiers": [{"max_market_cap_twd": 5_000_000_000, "bps": 20.0}]}
    )
    with pytest.raises(ConfigError, match="超出滑價級距"):
        slippage_bps(10_000_000_000, cfg)


def test_unsorted_tiers_raise(config_factory) -> None:
    cfg = config_factory(
        {
            "costs.slippage.tiers": [
                {"max_market_cap_twd": 10_000_000_000, "bps": 10.0},
                {"max_market_cap_twd": 5_000_000_000, "bps": 20.0},
            ]
        }
    )
    with pytest.raises(ConfigError, match="由小到大"):
        slippage_bps(1_000_000_000, cfg)


def test_adv_slippage_tiers(base_config: Config) -> None:
    assert adv_slippage_bps(40_000_000, base_config) == 45.0
    assert adv_slippage_bps(100_000_000, base_config) == 30.0
    assert adv_slippage_bps(1_000_000_000, base_config) == 20.0
    assert adv_slippage_bps(10_000_000_000, base_config) == 10.0


def test_adv_based_trade_cost(base_config: Config) -> None:
    # 100,000 × 0.1425% × 0.6 = 85.5；滑價 30 bps = 300；買進無稅
    assert trade_cost(
        100_000, is_buy=True, adv_twd=100_000_000, cfg=base_config
    ) == pytest.approx(385.5)
