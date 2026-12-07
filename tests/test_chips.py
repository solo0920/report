"""法人籌碼時窗測試。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.config import Config
from src.signals.chips import compute_chip_features


def _prices(calendar: pd.DatetimeIndex) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "stock_id": pd.Series(["A"] * len(calendar), dtype="string"),
            "date": calendar,
            "volume_shares": 100.0,
        }
    )


def _flows(calendar: pd.DatetimeIndex) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "stock_id": pd.Series(["A"] * len(calendar), dtype="string"),
            "date": calendar,
            "foreign_net_shares": 1.0,
            "trust_net_shares": 2.0,
        }
    )


def _events(signal: pd.Timestamp, entry: pd.Timestamp) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "stock_id": pd.Series(["A"], dtype="string"),
            "revenue_month": pd.to_datetime(["2024-01-01"]),
            "announce_date": signal,
            "signal_date": signal,
            "entry_date": entry,
        }
    )


def test_pre_and_post_windows(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", periods=30)
    result = compute_chip_features(
        _events(calendar[24], calendar[25]),
        _flows(calendar),
        _prices(calendar),
        base_config,
    ).iloc[0]

    assert result["foreign_pre20"] == pytest.approx(20.0 / 2000.0)
    assert result["trust_pre20"] == pytest.approx(40.0 / 2000.0)
    assert result["foreign_pre5"] == pytest.approx(5.0 / 500.0)
    assert result["trust_pre5"] == pytest.approx(10.0 / 500.0)
    assert result["foreign_post1"] == pytest.approx(1.0 / 100.0)
    assert result["trust_post1"] == pytest.approx(2.0 / 100.0)


def test_insufficient_history_gives_nan(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", periods=30)
    result = compute_chip_features(
        _events(calendar[10], calendar[11]),
        _flows(calendar),
        _prices(calendar),
        base_config,
    ).iloc[0]

    assert np.isnan(result["foreign_pre20"])
    assert result["foreign_pre5"] == pytest.approx(5.0 / 500.0)


def test_weekend_announcement_uses_completed_trading_days(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", periods=30)
    signal = pd.Timestamp("2024-01-27")  # 週六
    entry = pd.Timestamp("2024-01-29")  # 週一
    assert signal not in calendar
    assert entry in calendar

    result = compute_chip_features(
        _events(signal, entry), _flows(calendar), _prices(calendar), base_config
    ).iloc[0]

    assert result["foreign_pre20"] == pytest.approx(20.0 / 2000.0)
    assert result["foreign_post1"] == pytest.approx(1.0 / 100.0)


def test_future_flows_do_not_change_past_features(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", periods=30)
    events = _events(calendar[24], calendar[25])
    before = compute_chip_features(events, _flows(calendar), _prices(calendar), base_config)

    modified = _flows(calendar).copy()
    future = modified["date"] > calendar[25]
    modified.loc[future, ["foreign_net_shares", "trust_net_shares"]] = 1_000_000.0
    after = compute_chip_features(events, modified, _prices(calendar), base_config)

    feature_columns = [
        "foreign_pre20",
        "foreign_pre5",
        "foreign_post1",
        "trust_pre20",
        "trust_pre5",
        "trust_post1",
    ]
    pd.testing.assert_frame_equal(before[feature_columns], after[feature_columns])


def test_flow_on_non_trading_day_raises(base_config: Config) -> None:
    calendar = pd.bdate_range("2024-01-01", periods=30)
    flows = pd.concat(
        [
            _flows(calendar),
            pd.DataFrame(
                {
                    "stock_id": pd.Series(["A"], dtype="string"),
                    "date": [pd.Timestamp("2024-01-27")],
                    "foreign_net_shares": [0.0],
                    "trust_net_shares": [0.0],
                }
            ),
        ],
        ignore_index=True,
    )
    with pytest.raises(ValueError, match="非交易日"):
        compute_chip_features(
            _events(calendar[24], calendar[25]), flows, _prices(calendar), base_config
        )
