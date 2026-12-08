"""共用測試 fixture。"""

from __future__ import annotations

import pandas as pd
import pytest

from src.config import Config, load_config
from src.web.auth import OAuthProfile


class FakeOAuthClient:
    """測試用 Google OAuth client；不發出任何網路請求。"""

    def __init__(self, email: str = "solo4study@gmail.com", verified: bool = True) -> None:
        self.email = email
        self.verified = verified
        self.state: str | None = None
        self.code_challenge: str | None = None
        self.code: str | None = None
        self.code_verifier: str | None = None

    def authorization_url(self, *, state: str, code_challenge: str) -> str:
        self.state = state
        self.code_challenge = code_challenge
        return (
            "https://accounts.google.com/o/oauth2/v2/auth"
            f"?state={state}&code_challenge={code_challenge}"
            "&code_challenge_method=S256"
        )

    def exchange_code(self, *, code: str, code_verifier: str) -> str:
        self.code = code
        self.code_verifier = code_verifier
        return "fake-access-token"

    def fetch_profile(self, access_token: str) -> OAuthProfile:
        assert access_token == "fake-access-token"
        return OAuthProfile(email=self.email, email_verified=self.verified, subject="fake-sub")


class FrozenClock:
    """可手動前進的時鐘，用於 session／state 過期測試。"""

    def __init__(self, now: float = 1_000_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture(scope="session")
def fake_oauth_client_class() -> type[FakeOAuthClient]:
    """回傳 fake client 類別，讓各測試檔自行建立不同 email 的實例。"""
    return FakeOAuthClient


@pytest.fixture(scope="session")
def frozen_clock_class() -> type[FrozenClock]:
    """回傳可控制的時鐘類別。"""
    return FrozenClock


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
