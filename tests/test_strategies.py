"""策略訊號與 P0 優化後的行為測試。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.strategies.library import generate_signals


def _prices(n: int = 160) -> pd.DataFrame:
    calendar = pd.bdate_range("2020-01-01", periods=n)
    close = 100.0 + np.arange(n) * 0.2 + np.sin(np.arange(n) / 5.0) * 3.0
    return pd.DataFrame(
        {
            "date": calendar,
            "open_adj": close,
            "high_adj": close + 1.0,
            "low_adj": close - 1.0,
            "close_adj": close,
            "volume_shares": 1_000_000.0,
            "turnover_twd": 100_000_000.0,
        }
    )


def test_sma_cross_target_matches_definition() -> None:
    prices = _prices()
    result = generate_signals(prices, "sma_cross")
    expected = (
        (prices["close_adj"].rolling(20).mean() > prices["close_adj"].rolling(60).mean())
        .fillna(False)
        .astype(int)
    )
    assert result["target"].tolist() == expected.tolist()
    assert result.loc[result["signal"] == 1, "target"].eq(1).all()


def test_future_prices_do_not_change_past_signals() -> None:
    prices = _prices()
    cutoff = pd.Timestamp("2020-05-01")
    for key in ("sma_cross", "rsi_reversion", "bollinger_reversion", "breakout"):
        before = generate_signals(prices, key)
        modified = prices.copy()
        modified.loc[modified["date"] >= cutoff, "close_adj"] *= 2.0
        after = generate_signals(modified, key)
        pd.testing.assert_series_equal(
            before.loc[before["date"] < cutoff, "target"].reset_index(drop=True),
            after.loc[after["date"] < cutoff, "target"].reset_index(drop=True),
        )


def test_entry_exit_signal_is_consistent() -> None:
    prices = _prices()
    result = generate_signals(prices, "sma_cross")
    target = result["target"].to_numpy()
    signal = result["signal"].to_numpy()
    expected = np.zeros(len(target), dtype=int)
    expected[0] = target[0]
    expected[1:] = target[1:] - target[:-1]
    assert signal.tolist() == expected.tolist()
