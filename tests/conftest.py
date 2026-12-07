"""共用測試 fixture。"""

from __future__ import annotations

import pandas as pd
import pytest

from src.config import Config, load_config


@pytest.fixture(scope="session")
def base_config() -> Config:
    """載入專案實際的 config/main.yaml。"""
    return load_config()


@pytest.fixture
def config_factory(base_config: Config):
    """回傳一個可套用點號路徑覆寫的 Config 工廠（不修改 base_config）。"""

    def factory(overrides: dict | None = None) -> Config:
        return base_config.with_overrides(overrides or {})

    return factory


@pytest.fixture
def surp_config(base_config: Config) -> Config:
    """SURP 測試用設定：補上尚未決策的 sigma_floor 與基期門檻。"""
    return base_config.with_overrides(
        {"surp.sigma_floor": 0.001, "surp.min_base_revenue_twd": 0.0}
    )


@pytest.fixture
def make_revenue():
    """建立月營收測試資料：給定起始月與營收數列，公告日暫設次月 10 日。"""

    def factory(
        stock_id: str,
        start: str,
        revenues: list[float],
        announce_offset_days: int = 10,
    ) -> pd.DataFrame:
        months = pd.period_range(start, periods=len(revenues), freq="M").to_timestamp()
        frame = pd.DataFrame(
            {
                "stock_id": pd.Series([stock_id] * len(revenues), dtype="string"),
                "revenue_month": months,
                "revenue": pd.Series(revenues, dtype="float64"),
            }
        )
        frame["announce_date"] = (
            frame["revenue_month"]
            + pd.offsets.MonthEnd(0)
            + pd.Timedelta(days=announce_offset_days)
        )
        return frame

    return factory
