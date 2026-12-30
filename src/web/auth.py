"""本機控制台的 Google OAuth 管理者認證。

設計原則：
- **Fail closed**：沒有設定 Google client id／secret 時，不提供任何繞過登入的方式。
- **只允許 allowlist**：`config/main.yaml` 的 `auth.admin_emails` 預設只有 `solo4study@gmail.com`。
- **Authorization Code + PKCE + state**：state 同時存在伺服器端與 HttpOnly cookie，避免登入 CSRF 與重放。
- **Session 只放隨機 token**：伺服器端保存 session，cookie 不含 email 或簽章密鑰。
- **Session 持久化**：預設寫入 `.run/sessions.json`，只存 token 的 SHA-256 雜湊與到期時間，
  檔案權限 600；重啟後仍可沿用，登出或到期即刪除。
- 只用標準函式庫，不新增第三方認證套件。

本模組只處理認證；資料分級與 Demo 唯讀規則見 `docs/DATA_TERMS.md`、`docs/DEMO_MODE_SPEC.md`。
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from src.config import PROJECT_ROOT, Config

PUBLIC_PATHS = frozenset(
    {"/login", "/auth/login", "/auth/callback", "/auth/logout", "/api/auth/me"}
)
PUBLIC_PREFIXES = ("/static/",)


class OAuthError(RuntimeError):
    """OAuth 流程錯誤；`code` 是給登入頁顯示的穩定性錯誤代碼。"""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class OAuthProfile:
    """Google userinfo 的最小必要欄位。"""

    email: str
    email_verified: bool
    subject: str | None = None


@dataclass(frozen=True)
class AdminSession:
    """已登入的管理者 session。"""

    email: str
    expires_at: float


@dataclass(frozen=True)
class PendingLogin:
    """一次尚未完成的 OAuth 登入。"""

    state: str
    code_verifier: str
    next_path: str
    expires_at: float


class OAuthClient(Protocol):
    """Google OAuth 的最小介面；測試可注入 fake。"""

    def authorization_url(self, *, state: str, code_challenge: str) -> str:
        """回傳 Google 授權頁 URL。"""
        ...

    def exchange_code(self, *, code: str, code_verifier: str) -> str:
        """以 authorization code 換取 access token。"""
        ...

    def fetch_profile(self, access_token: str) -> OAuthProfile:
        """以 access token 取得使用者 profile。"""
        ...


class GoogleOAuthClient:
    """Google OAuth 2.0／OpenID Connect 的標準函式庫實作。"""

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        authorization_endpoint: str,
        token_endpoint: str,
        userinfo_endpoint: str,
        scopes: tuple[str, ...] = ("openid", "email", "profile"),
        timeout_seconds: float = 15.0,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.authorization_endpoint = authorization_endpoint
        self.token_endpoint = token_endpoint
        self.userinfo_endpoint = userinfo_endpoint
        self.scopes = scopes
        self.timeout_seconds = timeout_seconds

    def authorization_url(self, *, state: str, code_challenge: str) -> str:
        """建立 Google 授權 URL；state 與 PKCE challenge 由呼叫端產生。"""
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.scopes),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "access_type": "online",
            "prompt": "select_account",
        }
        return f"{self.authorization_endpoint}?{urllib.parse.urlencode(params)}"

    def exchange_code(self, *, code: str, code_verifier: str) -> str:
        """以 authorization code 換取 access token；失敗一律轉成 OAuthError。"""
        payload = self._request_json(
            self.token_endpoint,
            method="POST",
            form={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "code": code,
                "code_verifier": code_verifier,
                "grant_type": "authorization_code",
                "redirect_uri": self.redirect_uri,
            },
            error_code="exchange",
        )
        token = payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise OAuthError("exchange", "Google token response 缺少 access_token")
        return token

    def fetch_profile(self, access_token: str) -> OAuthProfile:
        """讀取 Google userinfo；email 一律轉小寫。"""
        payload = self._request_json(
            self.userinfo_endpoint,
            method="GET",
            access_token=access_token,
            error_code="profile",
        )
        email = str(payload.get("email") or "").strip().lower()
        verified_value = payload.get("email_verified")
        verified = verified_value is True or str(verified_value).lower() == "true"
        subject = payload.get("sub")
        return OAuthProfile(
            email=email,
            email_verified=verified,
            subject=str(subject) if subject is not None else None,
        )

    def _request_json(
        self,
        url: str,
        *,
        method: str,
        form: dict[str, str] | None = None,
        access_token: str | None = None,
        error_code: str,
    ) -> dict[str, Any]:
        headers = {"Accept": "application/json"}
        data: bytes | None = None
        if form is not None:
            data = urllib.parse.urlencode(form).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise OAuthError(error_code, f"Google OAuth HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OAuthError("network", "無法連線到 Google OAuth") from exc
        except json.JSONDecodeError as exc:
            raise OAuthError(error_code, "Google OAuth 回應格式錯誤") from exc
        except UnicodeDecodeError as exc:
            raise OAuthError(error_code, "Google OAuth 回應編碼錯誤") from exc
        if not isinstance(payload, dict):
            raise OAuthError(error_code, "Google OAuth 回應不是物件")
        return payload


class AdminAuth:
    """管理者 session、OAuth state 與 allowlist 的集中管理。"""

    def __init__(
        self,
        cfg: Config,
        *,
        client: OAuthClient | None = None,
        clock: Callable[[], float] = time.time,
        token_factory: Callable[[], str] | None = None,
        persist_sessions: bool = True,
        session_store: Path | None = None,
    ) -> None:
        self.cfg = cfg
        emails = cfg.get("auth.admin_emails", [])
        if isinstance(emails, str):
            emails = [emails]
        self.admin_emails = frozenset(
            email.strip().lower()
            for email in emails
            if isinstance(email, str) and email.strip()
        )
        self.cookie_name = str(cfg.get("auth.session_cookie", "surp_console_session"))
        self.state_cookie_name = str(cfg.get("auth.state_cookie", "surp_oauth_state"))
        self.cookie_secure = bool(cfg.get("auth.cookie_secure", False))
        self.session_max_age = int(cfg.get("auth.session_max_age_seconds", 28800))
        self.state_max_age = int(cfg.get("auth.login_state_max_age_seconds", 600))
        self.client_id_env = str(cfg.get("auth.google.client_id_env", "GOOGLE_OAUTH_CLIENT_ID"))
        self.client_secret_env = str(
            cfg.get("auth.google.client_secret_env", "GOOGLE_OAUTH_CLIENT_SECRET")
        )
        self.redirect_uri = str(cfg.get("auth.google.redirect_uri", ""))
        _validate_loopback_redirect(self.redirect_uri)
        self._clock = clock
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._client = client if client is not None else self._build_client(cfg)
        self._persist_sessions = persist_sessions
        if session_store is not None:
            self._session_store = session_store
        else:
            raw_store = Path(str(cfg.get("auth.session_store", ".run/sessions.json"))).expanduser()
            self._session_store = (
                raw_store if raw_store.is_absolute() else PROJECT_ROOT / raw_store
            )
        self._sessions: dict[str, AdminSession] = {}
        self._pending: dict[str, PendingLogin] = {}
        self._lock = threading.Lock()
        self._load_sessions()

    @property
    def configured(self) -> bool:
        """Google OAuth 是否已具備 client id／secret。"""
        return self._client is not None

    @property
    def session_store(self) -> Path:
        """session 持久化檔案路徑；僅供啟動訊息與測試讀取。"""
        return self._session_store

    def is_admin(self, email: str) -> bool:
        """判斷 email 是否在管理者 allowlist；大小寫不敏感。"""
        return email.strip().lower() in self.admin_emails

    def start_login(self, next_path: str | None = None) -> tuple[str, str]:
        """建立 state／PKCE 並回傳 `(state, authorization_url)`。"""
        if self._client is None:
            raise OAuthError("config", "尚未設定 Google OAuth")
        state = self._token_factory()
        verifier = secrets.token_urlsafe(64)
        pending = PendingLogin(
            state=state,
            code_verifier=verifier,
            next_path=safe_next_path(next_path),
            expires_at=self._clock() + self.state_max_age,
        )
        with self._lock:
            self._prune_locked()
            while len(self._pending) >= 100:
                self._pending.pop(next(iter(self._pending)))
            self._pending[state] = pending
        url = self._client.authorization_url(
            state=state,
            code_challenge=code_challenge(verifier),
        )
        return state, url

    def consume_pending(self, state: str) -> PendingLogin | None:
        """取出並刪除 pending login；state 只能使用一次。"""
        with self._lock:
            self._prune_locked()
            pending = self._pending.pop(state, None)
        if pending is None or pending.expires_at <= self._clock():
            return None
        return pending

    def complete_login(self, code: str, code_verifier: str) -> OAuthProfile:
        """完成 token exchange 與 userinfo 驗證，並檢查管理者 allowlist。"""
        if self._client is None:
            raise OAuthError("config", "尚未設定 Google OAuth")
        access_token = self._client.exchange_code(code=code, code_verifier=code_verifier)
        profile = self._client.fetch_profile(access_token)
        if not profile.email:
            raise OAuthError("profile", "Google 未回傳 email")
        if not profile.email_verified:
            raise OAuthError("unverified", "Google email 未驗證")
        if not self.is_admin(profile.email):
            raise OAuthError("not_admin", "此 Google 帳號沒有管理者權限")
        return profile

    def create_session(self, email: str) -> str:
        """為已驗證的管理者建立 session，回傳 cookie token。"""
        normalized = email.strip().lower()
        if not self.is_admin(normalized):
            raise OAuthError("not_admin", "此 Google 帳號沒有管理者權限")
        token = self._token_factory()
        session = AdminSession(email=normalized, expires_at=self._clock() + self.session_max_age)
        with self._lock:
            self._prune_locked()
            while len(self._sessions) >= 20:
                self._sessions.pop(next(iter(self._sessions)))
            self._sessions[_session_key(token)] = session
            self._save_locked()
        return token

    def get_session(self, token: str | None) -> AdminSession | None:
        """依 cookie token 取得有效 session；過期即刪除。"""
        if not token:
            return None
        with self._lock:
            pruned = self._prune_locked()
            session = self._sessions.get(_session_key(token))
            if pruned:
                self._save_locked()
        if session is None or session.expires_at <= self._clock():
            return None
        return session

    def destroy_session(self, token: str | None) -> None:
        """登出：刪除伺服器端 session。"""
        if not token:
            return
        with self._lock:
            removed = self._sessions.pop(_session_key(token), None)
            if removed is not None:
                self._save_locked()

    def _load_sessions(self) -> None:
        """從本機 store 載入未過期、且仍在 allowlist 的 session。"""
        if not self._persist_sessions or not self._session_store.is_file():
            return
        try:
            payload = json.loads(self._session_store.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        raw = payload.get("sessions", {}) if isinstance(payload, dict) else {}
        if not isinstance(raw, dict):
            return
        now = self._clock()
        loaded: dict[str, AdminSession] = {}
        for key, value in raw.items():
            if not isinstance(key, str) or not isinstance(value, dict):
                continue
            if len(key) != 64 or any(char not in "0123456789abcdef" for char in key):
                continue
            email = str(value.get("email", "")).strip().lower()
            try:
                expires_at = float(value.get("expires_at", 0.0))
            except (TypeError, ValueError):
                continue
            if email in self.admin_emails and expires_at > now:
                loaded[key] = AdminSession(email=email, expires_at=expires_at)
        self._sessions = loaded

    def _save_locked(self) -> None:
        """原子寫入 session store；只存 token 雜湊與到期時間。"""
        if not self._persist_sessions:
            return
        payload = {
            "version": 1,
            "sessions": {
                key: {"email": session.email, "expires_at": session.expires_at}
                for key, session in self._sessions.items()
            },
        }
        try:
            self._session_store.parent.mkdir(parents=True, exist_ok=True)
            temp = self._session_store.with_name(f"{self._session_store.name}.tmp")
            temp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.chmod(temp, 0o600)
            temp.replace(self._session_store)
        except OSError as exc:
            print(f"session store 寫入失敗：{exc}", file=sys.stderr)

    def _prune_locked(self) -> bool:
        now = self._clock()
        sessions = {
            token: session for token, session in self._sessions.items() if session.expires_at > now
        }
        changed = len(sessions) != len(self._sessions)
        self._sessions = sessions
        self._pending = {
            state: pending for state, pending in self._pending.items() if pending.expires_at > now
        }
        return changed

    def _build_client(self, cfg: Config) -> GoogleOAuthClient | None:
        client_id = os.environ.get(self.client_id_env, "").strip()
        client_secret = os.environ.get(self.client_secret_env, "").strip()
        if not client_id or not client_secret:
            return None
        scopes = tuple(str(scope) for scope in cfg.get("auth.google.scopes", ["openid", "email", "profile"]))
        return GoogleOAuthClient(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=str(cfg.get("auth.google.redirect_uri", "")),
            authorization_endpoint=str(
                cfg.get("auth.google.authorization_endpoint", "https://accounts.google.com/o/oauth2/v2/auth")
            ),
            token_endpoint=str(
                cfg.get("auth.google.token_endpoint", "https://oauth2.googleapis.com/token")
            ),
            userinfo_endpoint=str(
                cfg.get("auth.google.userinfo_endpoint", "https://openidconnect.googleapis.com/v1/userinfo")
            ),
            scopes=scopes,
            timeout_seconds=float(cfg.get("auth.google.timeout_seconds", 15.0)),
        )


def _session_key(token: str) -> str:
    """session store 只保存 token 的 SHA-256 雜湊，不保存 cookie 原文。"""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def code_challenge(verifier: str) -> str:
    """計算 PKCE S256 challenge（base64url、無 padding）。"""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def safe_next_path(value: str | None) -> str:
    """只允許站內相對路徑，避免 open redirect。"""
    if not value:
        return "/"
    decoded = urllib.parse.unquote(value)
    if not decoded.startswith("/") or decoded.startswith("//"):
        return "/"
    if "\\" in decoded or any(ord(char) < 32 for char in decoded):
        return "/"
    if decoded.startswith("/auth/") or decoded.startswith("/login"):
        return "/"
    return value


def is_public_path(path: str) -> bool:
    """登入頁與靜態資源不需要 session。"""
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


_ERROR_MESSAGES = {
    "denied": "你取消了 Google 登入。",
    "state": "登入流程已過期或已被使用，請重新登入。",
    "exchange": "Google 登入驗證失敗，請稍後再試。",
    "network": "目前無法連線到 Google，請稍後再試。",
    "profile": "Google 未回傳可用的帳號資訊。",
    "unverified": "此 Google 帳號的 email 尚未驗證。",
    "not_admin": "此 Google 帳號沒有管理者權限。",
    "config": "尚未設定 Google OAuth。",
}


def render_login_page(
    auth: AdminAuth,
    *,
    error: str | None = None,
    next_path: str = "/",
    logged_out: bool = False,
) -> str:
    """產生登入頁 HTML；錯誤只顯示固定訊息，不反射查詢字串。"""
    next_safe = safe_next_path(next_path)
    next_query = urllib.parse.quote(next_safe, safe="/")
    error_message = _ERROR_MESSAGES.get(error or "", "")
    if not auth.configured:
        redirect = html.escape(auth.redirect_uri or "http://127.0.0.1:8787/auth/callback")
        body = f"""
        <div class="notice">
          <h2>尚未設定 Google OAuth</h2>
          <p>本機完整資料只允許管理者登入後檢視。請先建立 Google OAuth 用戶端，並設定環境變數：</p>
          <pre>{html.escape(auth.client_id_env)}=...
{html.escape(auth.client_secret_env)}=...</pre>
          <p>授權重新導向 URI 必須是 <code>{redirect}</code>。</p>
        </div>
        """
    else:
        body = f"""
        <a class="google" href="/auth/login?next={html.escape(next_query)}">
          <span class="g">G</span> 使用 Google 管理者帳號登入
        </a>
        """
        if logged_out:
            body = '<p class="ok">已登出。請重新登入以繼續使用完整資料。</p>' + body
        if error_message:
            body = f'<p class="error">{html.escape(error_message)}</p>' + body
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="color-scheme" content="dark" />
  <title>管理者登入 · 量化智研 Quant Intelligence</title>
  <style>
    :root {{ color-scheme: dark; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; min-height: 100vh; display: grid; place-items: center;
      background: #070b10; color: #e6edf3;
      font: 15px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", sans-serif;
      padding: 24px;
    }}
    .card {{
      width: min(460px, 100%); background: #0b1119; border: 1px solid #1f2a37;
      border-radius: 18px; padding: 34px; box-shadow: 0 24px 80px rgba(0,0,0,.45);
    }}
    .brand {{ color: #5eead4; font-weight: 700; letter-spacing: .08em; font-size: 13px; }}
    h1 {{ margin: 10px 0 6px; font-size: 24px; }}
    p {{ color: #9aa7b4; }}
    .google {{
      display: flex; align-items: center; justify-content: center; gap: 10px;
      margin-top: 24px; padding: 13px 16px; border-radius: 11px;
      background: #fff; color: #111; text-decoration: none; font-weight: 600;
    }}
    .google:hover {{ filter: brightness(.96); }}
    .g {{ font-weight: 800; color: #4285f4; }}
    .error {{
      margin-top: 18px; padding: 11px 13px; border-radius: 10px;
      background: rgba(251,113,133,.10); border: 1px solid rgba(251,113,133,.25);
      color: #fda4af;
    }}
    .ok {{
      margin-top: 18px; padding: 11px 13px; border-radius: 10px;
      background: rgba(94,234,212,.08); border: 1px solid rgba(94,234,212,.22);
      color: #5eead4;
    }}
    .notice h2 {{ font-size: 18px; margin: 0 0 8px; }}
    pre {{
      overflow-x: auto; padding: 12px; border-radius: 10px;
      background: #070b10; border: 1px solid #1f2a37; color: #cbd5e1; font-size: 12px;
    }}
    code {{ color: #5eead4; }}
    .foot {{ margin-top: 22px; font-size: 11px; color: #64748b; }}
  </style>
</head>
<body>
  <main class="card">
    <div class="brand">QUANT INTELLIGENCE · 量化智研 · LOCAL CONSOLE</div>
    <h1>管理者登入</h1>
    <p>完整資料、原始線圖與報告生成只允許授權管理者使用。Demo 訪客不會經過這個入口。</p>
    {body}
    <p class="foot">只綁定 127.0.0.1；8787 不得被 Cloudflare Tunnel 指向。非投資建議。</p>
  </main>
</body>
</html>"""


def _validate_loopback_redirect(redirect_uri: str) -> None:
    parsed = urllib.parse.urlsplit(redirect_uri)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError(
            "auth.google.redirect_uri 必須是 http://127.0.0.1（或 localhost）的 loopback 位址"
        )
