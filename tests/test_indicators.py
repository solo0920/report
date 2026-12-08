"""技術指標數值與 point-in-time 測試。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.config import Config
from src.indicators.technical import bollinger, ema_clouds, indicator_frame, rsi, sma


def test_sma_and_bollinger() -> None:
    values = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    assert sma(values, 3).tolist()[2:] == [2.0, 3.0, 4.0]
    bands = bollinger(values, window=3, num_std=2)
    assert bands.loc[2, "middle"] == pytest.approx(2.0)
    assert bands.loc[2, "upper"] == pytest.approx(2.0 + 2.0 * np.std([1.0, 2.0, 3.0], ddof=0))


def test_rsi_all_gains_is_100() -> None:
    values = pd.Series(np.arange(1.0, 30.0))
    result = rsi(values, 14)
    assert result.iloc[-1] == pytest.approx(100.0)


def test_indicator_no_lookahead(base_config: Config) -> None:
    calendar = pd.bdate_range("2020-01-01", periods=120)
    close = 100.0 + np.arange(120) * 0.1
    prices = pd.DataFrame(
        {
            "date": calendar,
            "open_adj": close,
            "high_adj": close + 1.0,
            "low_adj": close - 1.0,
            "close_adj": close,
            "volume_shares": 1_000_000.0,
        }
    )
    before = indicator_frame(prices, base_config)
    modified = prices.copy()
    modified.loc[90:, "close_adj"] = modified.loc[90:, "close_adj"] * 3.0
    modified.loc[90:, "high_adj"] = modified.loc[90:, "high_adj"] * 3.0
    modified.loc[90:, "low_adj"] = modified.loc[90:, "low_adj"] * 0.5
    after = indicator_frame(modified, base_config)

    pandas_before = before.loc[before["date"] < calendar[90]].reset_index(drop=True)
    pandas_after = after.loc[after["date"] < calendar[90]].reset_index(drop=True)
    pd.testing.assert_frame_equal(pandas_before, pandas_after)


def test_indicator_frame_has_expected_columns(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", periods=260)
    close = pd.Series(np.linspace(100.0, 150.0, len(calendar)))
    prices = pd.DataFrame(
        {
            "date": calendar,
            "open_adj": close,
            "high_adj": close + 1.0,
            "low_adj": close - 1.0,
            "close_adj": close,
            "volume_shares": 1_000_000.0,
        }
    )
    frame = indicator_frame(prices, base_config)
    expected = {
        "sma_5",
        "sma_20",
        "sma_60",
        "sma_120",
        "sma_240",
        "boll_upper",
        "boll_middle",
        "boll_lower",
        "k",
        "d",
        "rsi",
        "macd",
        "signal",
        "histogram",
        "volume_ma",
    }
    assert expected <= set(frame.columns)


def test_ema_clouds_columns_and_shape() -> None:
    values = pd.Series(np.linspace(10.0, 30.0, 60))
    clouds = ema_clouds(
        values + 1.0,
        values - 1.0,
        values,
        pairs=[[5, 12], [8, 9]],
        source="hl2",
        ma_type="ema",
    )
    assert list(clouds.columns) == [
        "ema_cloud_1_short",
        "ema_cloud_1_long",
        "ema_cloud_2_short",
        "ema_cloud_2_long",
    ]
    assert clouds["ema_cloud_1_short"].iloc[-1] > clouds["ema_cloud_1_long"].iloc[-1]
    assert clouds["ema_cloud_1_short"].isna().iloc[:4].all()
    with pytest.raises(ValueError):
        ema_clouds(values, values, values, pairs=[[20, 10]])
