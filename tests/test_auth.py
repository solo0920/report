"""管理者 Google OAuth 與 session 的單元測試。"""

from __future__ import annotations

import json
import stat
import urllib.parse
from collections.abc import Callable
from typing import Any

import pytest

from src.config import Config
from src.web.auth import (
    AdminAuth,
    GoogleOAuthClient,
    OAuthError,
    code_challenge,
    render_login_page,
    safe_next_path,
)


def make_auth(
    cfg: Config,
    fake_client: Any,
    clock: Callable[[], float],
    *,
    email: str = "solo4study@gmail.com",
    verified: bool = True,
) -> AdminAuth:
    """建立使用 fake OAuth client 與可控時鐘的 AdminAuth。"""
    return AdminAuth(
        cfg,
        client=fake_client(email=email, verified=verified),
        clock=clock,
        persist_sessions=False,
    )


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, "/"),
        ("/", "/"),
        ("/api/overview", "/api/overview"),
        ("/reports/pilot_v0/research_report.md", "/reports/pilot_v0/research_report.md"),
        ("https://evil.example", "/"),
        ("//evil.example", "/"),
        ("/%2Fevil.example", "/"),
        ("/auth/login", "/"),
        ("/login?next=/x", "/"),
        ("/\\evil.example", "/"),
    ],
)
def test_safe_next_path(value: str | None, expected: str) -> None:
    assert safe_next_path(value) == expected


def test_pkce_challenge_matches_rfc_vector() -> None:
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert code_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_google_client_builds_authorization_url() -> None:
    client = GoogleOAuthClient(
        client_id="client-id",
        client_secret="client-secret",
        redirect_uri="http://127.0.0.1:8787/auth/callback",
        authorization_endpoint="https://accounts.google.com/o/oauth2/v2/auth",
        token_endpoint="https://oauth2.googleapis.com/token",
        userinfo_endpoint="https://openidconnect.googleapis.com/v1/userinfo",
    )
    url = client.authorization_url(state="state-123", code_challenge="challenge-456")
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert query["client_id"] == ["client-id"]
    assert query["redirect_uri"] == ["http://127.0.0.1:8787/auth/callback"]
    assert query["scope"] == ["openid email profile"]
    assert query["state"] == ["state-123"]
    assert query["code_challenge"] == ["challenge-456"]
    assert query["code_challenge_method"] == ["S256"]


def test_start_login_creates_single_use_state(
    base_config: Config, fake_oauth_client_class, frozen_clock_class
) -> None:
    clock = frozen_clock_class()
    auth = make_auth(base_config, fake_oauth_client_class, clock)
    state, url = auth.start_login("/api/overview")
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert query["state"] == [state]
    assert query["code_challenge_method"] == ["S256"]
    assert len(query["code_challenge"][0]) == 43

    pending = auth.consume_pending(state)
    assert pending is not None
    assert pending.next_path == "/api/overview"
    assert auth.consume_pending(state) is None


def test_pending_login_expires(
    base_config: Config, fake_oauth_client_class, frozen_clock_class
) -> None:
    clock = frozen_clock_class()
    auth = make_auth(base_config, fake_oauth_client_class, clock)
    state, _ = auth.start_login("/")
    clock.advance(auth.state_max_age + 1)
    assert auth.consume_pending(state) is None


def test_admin_login_and_session_lifecycle(
    base_config: Config, fake_oauth_client_class, frozen_clock_class
) -> None:
    clock = frozen_clock_class()
    auth = make_auth(base_config, fake_oauth_client_class, clock)
    profile = auth.complete_login("code", "verifier")
    assert profile.email == "solo4study@gmail.com"

    token = auth.create_session(profile.email)
    assert auth.get_session(token) is not None
    clock.advance(auth.session_max_age + 1)
    assert auth.get_session(token) is None

    token = auth.create_session(profile.email)
    auth.destroy_session(token)
    assert auth.get_session(token) is None


def test_non_admin_email_is_rejected(
    base_config: Config, fake_oauth_client_class, frozen_clock_class
) -> None:
    auth = make_auth(
        base_config,
        fake_oauth_client_class,
        frozen_clock_class(),
        email="someone@example.com",
    )
    with pytest.raises(OAuthError) as exc_info:
        auth.complete_login("code", "verifier")
    assert exc_info.value.code == "not_admin"
    with pytest.raises(OAuthError):
        auth.create_session("someone@example.com")


def test_unverified_email_is_rejected(
    base_config: Config, fake_oauth_client_class, frozen_clock_class
) -> None:
    auth = make_auth(
        base_config,
        fake_oauth_client_class,
        frozen_clock_class(),
        verified=False,
    )
    with pytest.raises(OAuthError) as exc_info:
        auth.complete_login("code", "verifier")
    assert exc_info.value.code == "unverified"


def test_login_is_disabled_without_env(
    base_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET", raising=False)
    auth = AdminAuth(base_config, persist_sessions=False)
    assert auth.configured is False
    with pytest.raises(OAuthError) as exc_info:
        auth.start_login("/")
    assert exc_info.value.code == "config"
    page = render_login_page(auth)
    assert "尚未設定 Google OAuth" in page
    assert "GOOGLE_OAUTH_CLIENT_ID" in page


def test_login_page_does_not_expose_allowlist(
    base_config: Config, fake_oauth_client_class, frozen_clock_class
) -> None:
    auth = make_auth(base_config, fake_oauth_client_class, frozen_clock_class())
    page = render_login_page(auth, error="not_admin", next_path="/api/overview")
    assert "/auth/login?next=/api/overview" in page
    assert "solo4study@gmail.com" not in page
    assert "沒有管理者權限" in page


def test_redirect_uri_must_be_loopback(
    base_config: Config, fake_oauth_client_class, frozen_clock_class
) -> None:
    cfg = base_config.with_overrides(
        {"auth.google.redirect_uri": "https://example.com/auth/callback"}
    )
    with pytest.raises(ValueError):
        make_auth(cfg, fake_oauth_client_class, frozen_clock_class())


def test_session_survives_restart_without_storing_raw_token(
    tmp_path, base_config: Config, fake_oauth_client_class, frozen_clock_class
) -> None:
    clock = frozen_clock_class()
    store = tmp_path / "sessions.json"
    auth = AdminAuth(
        base_config,
        client=fake_oauth_client_class(),
        clock=clock,
        session_store=store,
    )
    token = auth.create_session("solo4study@gmail.com")

    assert store.is_file()
    assert stat.S_IMODE(store.stat().st_mode) == 0o600
    payload = json.loads(store.read_text(encoding="utf-8"))
    assert token not in store.read_text(encoding="utf-8")
    assert all(len(key) == 64 for key in payload["sessions"])

    restarted = AdminAuth(
        base_config,
        client=fake_oauth_client_class(),
        clock=clock,
        session_store=store,
    )
    assert restarted.get_session(token) is not None

    clock.advance(auth.session_max_age + 1)
    assert restarted.get_session(token) is None

    token = restarted.create_session("solo4study@gmail.com")
    restarted.destroy_session(token)
    after_logout = AdminAuth(
        base_config,
        client=fake_oauth_client_class(),
        clock=clock,
        session_store=store,
    )
    assert after_logout.get_session(token) is None
