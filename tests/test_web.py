"""控制台 API 與執行管理測試。"""

from __future__ import annotations

import sys
import time
import urllib.parse
from io import BytesIO
from zipfile import ZipFile

import pandas as pd
import pytest
import yaml
from fastapi.testclient import TestClient

from src.config import PROJECT_ROOT, load_config
from src.web import history as history_api
from src.web import stocks as stocks_api
from src.web.app import ActionSpec, JobManager, app, pending_config_paths
from src.web.auth import AdminAuth
from src.web.pipeline import _eta


@pytest.fixture(scope="module")
def admin_auth(base_config, fake_oauth_client_class) -> AdminAuth:
    """測試用管理者認證：fake OAuth client，不連 Google。"""
    auth = AdminAuth(
        base_config,
        client=fake_oauth_client_class(),
        persist_sessions=False,
    )
    app.state.auth = auth
    return auth


@pytest.fixture(scope="module")
def client(admin_auth: AdminAuth) -> TestClient:
    token = admin_auth.create_session("solo4study@gmail.com")
    test_client = TestClient(app)
    test_client.cookies.set(admin_auth.cookie_name, token)
    return test_client


def test_unauthenticated_requests_are_blocked(admin_auth: AdminAuth) -> None:
    anonymous = TestClient(app)
    assert anonymous.get("/api/overview").status_code == 401
    assert anonymous.get("/api/config").status_code == 401
    response = anonymous.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/login?next=/")
    response = anonymous.get("/reports/pilot_v0/research_report.md", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/login?next=")
    assert response.headers["cache-control"] == "no-store"
    response = anonymous.get("/docs?x=1&y=2", follow_redirects=False)
    assert response.status_code == 303
    assert "x%3D1%26y%3D2" in response.headers["location"]


def test_auth_me_public(admin_auth: AdminAuth) -> None:
    anonymous = TestClient(app)
    assert anonymous.get("/api/auth/me").json() == {"authenticated": False, "email": None}
    assert client_me(admin_auth) == "solo4study@gmail.com"


def client_me(auth: AdminAuth) -> str | None:
    """建立一個獨立 client，檢查 /api/auth/me 的登入 email。"""
    test_client = TestClient(app)
    test_client.cookies.set(auth.cookie_name, auth.create_session("solo4study@gmail.com"))
    payload = test_client.get("/api/auth/me").json()
    assert payload["authenticated"] is True
    return payload["email"]


def test_login_page_and_oauth_redirect(admin_auth: AdminAuth) -> None:
    anonymous = TestClient(app)
    page = anonymous.get("/login")
    assert page.status_code == 200
    assert "/auth/login" in page.text

    response = anonymous.get("/auth/login?next=/api/overview", follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["state"][0]
    assert "code_challenge" in query
    assert admin_auth.state_cookie_name in anonymous.cookies


def test_oauth_callback_creates_admin_session(admin_auth: AdminAuth) -> None:
    anonymous = TestClient(app)
    login = anonymous.get("/auth/login?next=/api/overview", follow_redirects=False)
    location = login.headers["location"]
    state = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)["state"][0]

    callback = anonymous.get(
        f"/auth/callback?code=test-code&state={state}",
        follow_redirects=False,
    )
    assert callback.status_code == 303
    assert callback.headers["location"] == "/api/overview"
    assert admin_auth.cookie_name in anonymous.cookies
    assert anonymous.get("/api/overview").status_code == 200


def test_oauth_state_cannot_be_replayed(admin_auth: AdminAuth) -> None:
    anonymous = TestClient(app)
    login = anonymous.get("/auth/login", follow_redirects=False)
    state = urllib.parse.parse_qs(urllib.parse.urlsplit(login.headers["location"]).query)["state"][0]
    callback = f"/auth/callback?code=test-code&state={state}"
    assert anonymous.get(callback, follow_redirects=False).status_code == 303
    replay = anonymous.get(callback, follow_redirects=False)
    assert replay.status_code == 303
    assert replay.headers["location"] == "/login?error=state"


def test_oauth_callback_rejects_bad_state(admin_auth: AdminAuth) -> None:
    anonymous = TestClient(app)
    response = anonymous.get("/auth/callback?code=test-code&state=forged", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login?error=state"


def test_logout_destroys_session(admin_auth: AdminAuth) -> None:
    test_client = TestClient(app)
    test_client.cookies.set(admin_auth.cookie_name, admin_auth.create_session("solo4study@gmail.com"))
    assert test_client.get("/api/overview").status_code == 200
    response = test_client.post("/auth/logout", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login?logged_out=1"
    assert test_client.get("/api/overview").status_code == 401


def test_logout_without_session_redirects(admin_auth: AdminAuth) -> None:
    anonymous = TestClient(app)
    response = anonymous.post("/auth/logout", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login?logged_out=1"


def test_logged_out_message_is_shown(admin_auth: AdminAuth) -> None:
    page = TestClient(app).get("/login?logged_out=1")
    assert page.status_code == 200
    assert "已登出" in page.text


def test_same_origin_logout_is_allowed(admin_auth: AdminAuth) -> None:
    test_client = TestClient(app)
    response = test_client.post(
        "/auth/logout",
        headers={"origin": "http://testserver"},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_loopback_alias_origin_is_allowed(admin_auth: AdminAuth) -> None:
    test_client = TestClient(app, base_url="http://127.0.0.1:8787")
    response = test_client.post(
        "/auth/logout",
        headers={"origin": "http://localhost:8787"},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_cross_origin_post_is_rejected(admin_auth: AdminAuth) -> None:
    test_client = TestClient(app)
    test_client.cookies.set(admin_auth.cookie_name, admin_auth.create_session("solo4study@gmail.com"))
    response = test_client.post(
        "/api/runs",
        json={"action": "tests"},
        headers={"origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_index_serves_shell(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "量化智研" in response.text
    assert "Quant Intelligence" in response.text
    assert "作品集" in response.text
    assert "#/portfolio" in response.text
    assert "AI 實驗室" in response.text
    assert "#/ai-lab" in response.text
    assert "資料與 BI" in response.text
    assert "#/bi" in response.text
    assert 'id="page-portfolio"' in response.text
    assert 'id="page-platform"' in response.text
    assert 'id="page-ai-lab"' in response.text
    assert 'id="page-bi"' in response.text
    assert "/static/app.js" in response.text
    assert "個股分析" in response.text
    assert "#/stock" in response.text
    assert 'id="page-stock"' in response.text
    assert "交易策略" in response.text
    assert "#/strategies" in response.text
    assert 'id="page-strategies"' in response.text
    assert "技術指標" in response.text
    assert "#/indicators" in response.text
    assert 'id="page-indicators"' in response.text
    assert "歷史資料" in response.text
    assert "#/history" in response.text
    assert 'id="page-history"' in response.text
    assert "風險模型" in response.text
    assert "#/risk" in response.text
    assert 'id="page-risk"' in response.text


def test_authenticated_reports_static(client: TestClient) -> None:
    response = client.get("/reports/pilot_v0/research_report.md")
    assert response.status_code == 200
    assert "月營收" in response.text


def test_stock_search_and_profile(client: TestClient) -> None:
    search = client.get("/api/stocks/search", params={"q": "台積"})
    assert search.status_code == 200
    items = search.json()["items"]
    assert items[0]["stock_id"] == "2330"

    profile = client.get("/api/stocks/2330/profile", params={"version": "pilot_v1_method"})
    assert profile.status_code == 200
    payload = profile.json()
    assert payload["stock_id"] == "2330"
    assert payload["research"]["version"] == "pilot_v1_method"
    assert "sharpe" not in payload

    non_pilot = client.get("/api/stocks/search", params={"q": "2354"})
    assert non_pilot.status_code == 200
    assert non_pilot.json()["items"][0]["stock_id"] == "2354"
    non_pilot_profile = client.get("/api/stocks/2354/profile", params={"version": "pilot_v1_method"})
    assert non_pilot_profile.status_code == 200
    assert non_pilot_profile.json()["stock_id"] == "2354"
    assert "annualized_return" not in payload


def test_stock_ohlcv_and_indicators(client: TestClient) -> None:
    ohlcv = client.get("/api/stocks/2330/ohlcv", params={"limit": 50})
    assert ohlcv.status_code == 200
    rows = ohlcv.json()["rows"]
    assert len(rows) == 50
    assert {"date", "open", "high", "low", "close", "volume"} <= set(rows[0])

    indicators = client.get(
        "/api/stocks/2330/indicators",
        params={"names": "sma,bollinger,kd,rsi,macd", "limit": 50},
    )
    assert indicators.status_code == 200
    indicator_rows = indicators.json()["rows"]
    assert {"sma_20", "boll_upper", "k", "d", "rsi", "macd", "histogram"} <= set(
        indicator_rows[-1]
    )

    ema_clouds = client.get(
        "/api/stocks/2330/indicators",
        params={
            "names": "ema_clouds",
            "ema_pairs": "8:9,34:50",
            "ema_source": "hl2",
            "ema_type": "ema",
            "limit": 50,
        },
    )
    assert ema_clouds.status_code == 200
    cloud_row = ema_clouds.json()["rows"][-1]
    assert {"ema_cloud_1_short", "ema_cloud_1_long", "ema_cloud_2_short", "ema_cloud_2_long"} <= set(
        cloud_row
    )
    assert ema_clouds.json()["params"]["ema_clouds"]["pairs"] == [[8, 9], [34, 50]]

    invalid_cloud = client.get(
        "/api/stocks/2330/indicators",
        params={"names": "ema_clouds", "ema_pairs": "20:10"},
    )
    assert invalid_cloud.status_code == 400
    invalid_offset = client.get(
        "/api/stocks/2330/indicators",
        params={"names": "ema_clouds", "ema_offset": 51},
    )
    assert invalid_offset.status_code == 400


def test_stock_indicators_accept_parameter_overrides(client: TestClient) -> None:
    response = client.get(
        "/api/stocks/2330/indicators",
        params={"names": "sma", "sma_windows": "10,30", "limit": 10},
    )
    assert response.status_code == 200
    rows = response.json()["rows"]
    assert "sma_10" in rows[-1]
    assert "sma_30" in rows[-1]
    assert "sma_20" not in rows[-1]
    params = response.json()["params"]
    assert params["sma_windows"] == [10, 30]

    invalid = client.get(
        "/api/stocks/2330/indicators", params={"names": "sma", "sma_windows": "0"}
    )
    assert invalid.status_code == 400
    invalid_macd = client.get(
        "/api/stocks/2330/indicators",
        params={"names": "macd", "macd_fast": 30, "macd_slow": 20},
    )
    assert invalid_macd.status_code == 400


def test_stock_financial_analysis(client: TestClient) -> None:
    response = client.get(
        "/api/stocks/2330/financials", params={"version": "pilot_v1_method"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["periods"]
    assert payload["latest"]["net_margin"] is not None
    assert payload["dupont"]["tax_burden"] is not None
    assert payload["dupont"]["interest_burden"] is not None
    assert payload["dupont"]["ebit_margin"] is not None
    product = (
        payload["dupont"]["tax_burden"]
        * payload["dupont"]["interest_burden"]
        * payload["dupont"]["ebit_margin"]
        * payload["dupont"]["asset_turnover"]
        * payload["dupont"]["equity_multiplier"]
    )
    assert product == pytest.approx(payload["dupont"]["roe"], rel=1e-9)
    assert "annualized_volatility" in payload["risk"]
    assert payload["valuation"]["dividend_yield"] < 0.2
    keys: set[str] = set()

    def collect_keys(value: object) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                keys.add(str(key).lower())
                collect_keys(item)
        elif isinstance(value, list):
            for item in value:
                collect_keys(item)

    collect_keys(payload)
    assert "sharpe" not in keys
    assert "treynor" not in keys


def test_stock_quotes_and_context(client: TestClient) -> None:
    quotes = client.get("/api/stocks/quotes", params={"codes": "2330,2317"})
    assert quotes.status_code == 200
    assert quotes.json()["count"] == 2
    assert quotes.json()["items"][0]["last"] > 0

    context = client.get(
        "/api/stocks/2330/context", params={"version": "pilot_v1_method"}
    )
    assert context.status_code == 200
    payload = context.json()
    assert len(payload["above_moving_averages"]) == 3
    assert payload["range_52w"]["high"] >= payload["range_52w"]["low"]
    assert payload["relative_to_taiex"]


def test_stock_report_options_catalog(client: TestClient) -> None:
    response = client.get("/api/stocks/report/options")
    assert response.status_code == 200
    payload = response.json()
    sections = {item["id"]: item for item in payload["sections"]}
    assert {
        "summary",
        "financials",
        "industry",
        "strategies",
        "flows",
        "swot",
        "disclaimer",
    } <= set(sections)
    assert sections["disclaimer"]["required"] is True
    assert sections["disclaimer"]["id"] in payload["defaults"]
    assert sections["financials"]["title"] == "財務報告與會計報表分析"
    assert sections["industry"]["title"] == "同業比較"
    assert sections["flows"]["title"] == "籌碼面與法人買賣超"
    assert sections["swot"]["title"] == "長期觀察與量化檢核（非 SWOT）"
    assert sections["strategies"]["default"] is False
    assert "strategies" not in payload["defaults"]
    assert {item["key"] for item in payload["formats"]} == {
        "pdf",
        "markdown",
        "xlsx",
        "docx",
        "html",
        "pptx",
        "json",
    }
    assert {item["key"] for item in payload["presets"]} >= {"core", "financial", "full"}


@pytest.mark.parametrize(
    ("format_key", "magic", "media_type"),
    [
        ("pdf", b"%PDF", "application/pdf"),
        ("markdown", b"# ", "text/markdown"),
        ("xlsx", b"PK\x03\x04", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ("docx", b"PK\x03\x04", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("html", b"<!doctype html>", "text/html"),
        (
            "pptx",
            b"PK\x03\x04",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ),
        ("json", b"{", "application/json"),
    ],
)
def test_stock_report_exports_all_formats(client: TestClient, format_key: str, magic: bytes, media_type: str) -> None:
    response = client.post(
        "/api/stocks/2330/report",
        json={
            "sections": ["summary", "overview", "financials", "disclaimer"],
            "format": format_key,
            "title": "2330 測試報告",
        },
    )
    assert response.status_code == 200
    assert response.content.startswith(magic)
    assert media_type in response.headers["content-type"]
    disposition = response.headers["content-disposition"]
    assert "attachment" in disposition
    assert f".{format_key.replace('markdown', 'md')}" in disposition
    assert "filename*=UTF-8''" in disposition
    assert "no-store" in response.headers["cache-control"]
    assert len(response.headers["x-report-id"]) == 64


def test_stock_report_html_preview(client: TestClient) -> None:
    response = client.post(
        "/api/stocks/2330/report/preview",
        json={
            "sections": ["summary", "overview", "valuation", "disclaimer"],
            "title": "2330 HTML 預覽",
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "inline" in response.headers["content-disposition"]
    text = response.text
    assert text.startswith("<!doctype html>")
    assert "2330 HTML 預覽" in text
    assert "執行摘要" in text
    assert "公司基本資料與資料範圍" in text
    assert "免責聲明" in text
    assert "window.print()" in text
    terms = yaml.safe_load((PROJECT_ROOT / "config" / "forbidden_terms.yaml").read_text(encoding="utf-8"))["terms"]
    assert not [term for term in terms if term in text]


def test_stock_report_powerpoint_contains_sections(client: TestClient) -> None:
    response = client.post(
        "/api/stocks/2330/report",
        json={
            "sections": ["summary", "financials", "disclaimer"],
            "format": "pptx",
        },
    )
    assert response.status_code == 200
    with ZipFile(BytesIO(response.content)) as archive:
        slides = [
            name
            for name in archive.namelist()
            if name.startswith("ppt/slides/slide") and name.endswith(".xml")
        ]
        assert slides
        xml = "".join(archive.read(name).decode("utf-8") for name in slides)
    assert "執行摘要" in xml
    assert "財務報告與會計報表分析" in xml
    assert "免責聲明" in xml


def test_stock_report_json_structure(client: TestClient) -> None:
    response = client.post(
        "/api/stocks/2330/report",
        json={
            "sections": ["summary", "financials", "disclaimer"],
            "format": "json",
            "title": "2330 JSON 測試",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["schema_version"] == 1
    assert payload["title"] == "2330 JSON 測試"
    assert payload["stock"]["stock_id"] == "2330"
    assert payload["stock"]["name"]
    # 資料會隨每日維護與 holdout 合併更新；預期日期由目前本機資料推導，避免硬編碼快照日。
    data = stocks_api._data()
    prices = data["prices"]
    prices = prices.loc[prices["stock_id"].astype(str) == "2330"]
    financials = data["financials"]
    financials = financials.loc[financials["stock_id"].astype(str) == "2330"]
    expected_price = pd.to_datetime(prices["date"]).max().strftime("%Y-%m-%d")
    expected_financials = pd.to_datetime(financials["date"]).max().strftime("%Y-%m-%d")
    assert payload["dataset_as_of"]["price"] == expected_price
    assert payload["dataset_as_of"]["financials"] == expected_financials
    assert payload["data_as_of"] == max(value for value in payload["dataset_as_of"].values() if value)
    assert payload["report_id"]
    assert isinstance(payload["git_dirty"], bool)
    assert "財報" not in payload["stale_datasets"]
    assert len(payload["freshness"]) == 5
    assert [item["id"] for item in payload["sections"]] == [
        "summary",
        "financials",
        "disclaimer",
    ]
    summary = payload["sections"][0]
    assert summary["metrics"]
    assert all({"label", "value", "note"} <= set(metric) for metric in summary["metrics"])
    financials = payload["sections"][1]
    assert financials["tables"]
    assert all({"title", "columns", "rows", "note", "align"} <= set(table) for table in financials["tables"])
    assert all(len(row) == len(table["columns"]) for table in financials["tables"] for row in table["rows"])
    charts = [chart for section in payload["sections"] for chart in section["charts"]]
    if charts:
        assert all({"title", "caption", "aspect_ratio", "png_bytes"} <= set(chart) for chart in charts)
        assert "base64" not in response.text
    joined = response.text
    terms = yaml.safe_load((PROJECT_ROOT / "config" / "forbidden_terms.yaml").read_text(encoding="utf-8"))["terms"]
    assert not [term for term in terms if term in joined]


def test_stock_report_selected_sections_and_content(client: TestClient) -> None:
    response = client.post(
        "/api/stocks/2330/report",
        json={
            "sections": ["revenue", "financials", "flows"],
            "format": "markdown",
        },
    )
    assert response.status_code == 200
    text = response.text
    assert "月營收與 SURP" in text
    assert "財務報告與會計報表分析" in text
    assert "籌碼面與法人買賣超" in text
    assert "免責聲明" in text
    assert "執行摘要" not in text
    assert "技術指標數據" not in text
    assert "長期觀察與量化檢核" not in text
    terms = yaml.safe_load((PROJECT_ROOT / "config" / "forbidden_terms.yaml").read_text(encoding="utf-8"))["terms"]
    assert not [term for term in terms if term in text]


def test_stock_report_non_pilot_valuation_fallback(client: TestClient) -> None:
    response = client.post(
        "/api/stocks/2354/report",
        json={"sections": ["summary", "overview", "valuation"], "format": "markdown"},
    )
    assert response.status_code == 200
    text = response.text
    assert "# 2354 鴻準 個股研究報告" in text
    assert "全市場候選清單" in text
    # 非 pilot 標的的估值取本機合併資料最新一列；數值隨每日更新，不硬編碼歷史快照。
    valuation = stocks_api._data()["valuation"]
    valuation = valuation.loc[valuation["stock_id"].astype(str) == "2354"].sort_values("date")
    latest = valuation.iloc[-1]
    assert f"{float(latest['per']):.2f}" in text
    assert f"{float(latest['dividend_yield']):.2f}%" in text
    assert "全報告" not in text


def test_stock_report_strategy_and_industry_guards(client: TestClient) -> None:
    response = client.post(
        "/api/stocks/2330/report",
        json={
            "sections": ["industry", "strategies", "swot", "disclaimer"],
            "format": "markdown",
        },
    )
    assert response.status_code == 200
    text = response.text
    assert "pilot 宇宙等權組合" in text
    assert "不是本檔的個股績效" in text
    assert "單檔 Sharpe" not in text
    assert "單檔策略年化" not in text
    assert "個股回測曲線" not in text
    if "同產業比較" in text:
        assert "沒有可驗證的上下游供應鏈對照表" in text


def test_stock_report_risk_section_is_descriptive(client: TestClient) -> None:
    response = client.post(
        "/api/stocks/2330/report",
        json={"sections": ["risk", "disclaimer"], "format": "json"},
    )
    assert response.status_code == 200
    payload = response.json()
    section = next(item for item in payload["sections"] if item["id"] == "risk")
    labels = {metric["label"] for metric in section["metrics"]}
    assert {"年化波動度", "Beta vs TAIEX", "最大回撤（窗口）"}.issubset(labels)
    assert not any("Sharpe" in label for label in labels)


def test_stock_report_bundles_and_diff(client: TestClient) -> None:
    bundles = client.get("/api/stocks/reports/bundles").json()["items"]
    if not bundles:
        pytest.skip("本機沒有 frozen stock report bundle")
    old = bundles[0]["id"]
    new = bundles[-1]["id"]
    response = client.get(f"/api/stocks/reports/diff?old={old}&new={new}")
    assert response.status_code == 200
    payload = response.json()
    assert payload["old"] == old
    assert payload["new"] == new
    assert "changes" in payload["diff"]
    assert "報告 Diff" in payload["markdown"]

    invalid = client.get("/api/stocks/reports/diff?old=../etc&new=../etc")
    assert invalid.status_code in {400, 404}


def test_stock_report_validation_and_auth(client: TestClient) -> None:
    unknown = client.post(
        "/api/stocks/2330/report",
        json={"sections": ["summary", "not_a_section"], "format": "pdf"},
    )
    assert unknown.status_code == 400
    bad_format = client.post(
        "/api/stocks/2330/report",
        json={"sections": ["summary"], "format": "exe"},
    )
    assert bad_format.status_code == 422
    missing = client.post(
        "/api/stocks/9999/report",
        json={"sections": ["summary"], "format": "pdf"},
    )
    assert missing.status_code == 404
    unknown_preview = client.post(
        "/api/stocks/2330/report/preview",
        json={"sections": ["summary", "not_a_section"]},
    )
    assert unknown_preview.status_code == 400
    missing_preview = client.post(
        "/api/stocks/9999/report/preview",
        json={"sections": ["summary"]},
    )
    assert missing_preview.status_code == 404

    anonymous = TestClient(app)
    assert anonymous.get("/api/stocks/report/options").status_code == 401
    assert (
        anonymous.post(
            "/api/stocks/2330/report",
            json={"sections": ["summary"], "format": "pdf"},
        ).status_code
        == 401
    )
    assert (
        anonymous.post(
            "/api/stocks/2330/report/preview",
            json={"sections": ["summary"]},
        ).status_code
        == 401
    )


def test_research_shell_has_report_builder(client: TestClient) -> None:
    script = client.get("/static/app.js").text
    for label in (
        "個股研究報告產生器",
        "報告標題（選填）",
        "預覽報告",
        "產生報告",
        "/api/stocks/report/options",
        "/report/preview",
        "reportFilenameFromDisposition",
    ):
        assert label in script
    styles = client.get("/static/styles.css").text
    assert ".report-builder-grid" in styles
    assert ".report-section-groups" in styles


def test_strategy_library_and_signals(client: TestClient) -> None:
    strategies = client.get("/api/strategies").json()["items"]
    assert len(strategies) >= 6
    assert {"sma_cross", "macd_cross", "rsi_reversion"} <= {item["key"] for item in strategies}

    signals = client.get(
        "/api/stocks/2330/signals", params={"strategy": "sma_cross"}
    )
    assert signals.status_code == 200
    payload = signals.json()
    assert payload["entries"]
    assert payload["stats"]["n_entries"] >= 1
    assert "annualized_return" not in payload

    regimes = client.get("/api/strategies/sma_cross/regimes")
    assert regimes.status_code == 200
    body = regimes.json()
    assert body["overall"]["n_days"] > 0
    assert {row["grade"] for row in body["regimes"]} <= {"A", "B", "C", "D", "E", "N/A"}
    assert any(row["bucket"] == "N/A" for row in body["regimes"])
    assert next(row for row in body["regimes"] if row["bucket"] == "N/A")["grade"] == "N/A"


def test_strategy_management_update_and_reset(client: TestClient) -> None:
    updated = client.post(
        "/api/strategies/sma_cross",
        json={
            "params": {"fast": 10, "slow": 30},
            "status": "draft",
            "enabled": False,
            "tags": ["均線", "測試"],
            "notes": "test override",
        },
    )
    assert updated.status_code == 200
    payload = updated.json()
    assert payload["params"] == {"fast": 10, "slow": 30}
    assert payload["status"] == "draft"
    assert payload["enabled"] is False
    assert client.get(
        "/api/stocks/2330/signals", params={"strategy": "sma_cross"}
    ).status_code == 409

    reset = client.post("/api/strategies/sma_cross/reset")
    assert reset.status_code == 200
    assert reset.json()["enabled"] is True
    assert reset.json()["params"] == {"fast": 20, "slow": 60}


def test_stock_pivots(client: TestClient) -> None:
    response = client.get(
        "/api/stocks/2330/pivots", params={"left": 5, "right": 5, "limit": 50}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["left"] == 5
    assert payload["rows"]
    assert {row["type"] for row in payload["rows"]} <= {"high", "low"}
    invalid = client.get("/api/stocks/2330/pivots", params={"left": 0})
    assert invalid.status_code == 400


def test_pipeline_summary(client: TestClient) -> None:
    response = client.get("/api/pipeline")
    assert response.status_code == 200
    payload = response.json()
    assert "nodes" in payload
    assert "coverage" in payload
    assert len(payload["nodes"]) >= 10
    assert payload["coverage"]["universe_total"] > 0
    assert {node["unit"] for node in payload["nodes"]} <= {"股票", "事件", "執行"}
    assert payload["coverage"]["datasets"]["daily_prices"]["missing"] == (
        payload["coverage"]["universe_total"]
        - payload["coverage"]["datasets"]["daily_prices"]["stocks"]
    )
    nodes = {node["id"]: node for node in payload["nodes"]}
    assert nodes["actions"]["unit"] == "股票"
    assert nodes["actions"]["counts"]["done"] == payload["coverage"]["actions"]["checked_stocks"]
    assert nodes["actions"]["counts"]["unprocessed"] == payload["coverage"]["actions"]["missing"]
    assert nodes["gap"]["unit"] == "事件"
    assert payload["eta"]["measured"] in {True, False}


def test_risk_summary(client: TestClient) -> None:
    response = client.get("/api/risk")
    assert response.status_code == 200
    payload = response.json()
    assert "factor_names" in payload
    assert "validation" in payload
    assert payload["factor_names"][0] == "market"


def test_models_summary(client: TestClient) -> None:
    response = client.get("/api/models")
    assert response.status_code == 200
    payload = response.json()
    assert payload["models"]
    ids = {model["id"] for model in payload["models"]}
    assert "reduced_barra_v1" in ids
    assert {model["status"] for model in payload["models"]} <= {
        "ok", "warn", "failed", "baseline", "unprocessed"
    }
    barra = next(model for model in payload["models"] if model["id"] == "reduced_barra_v1")
    assert "\\sigma_p^2" in barra["formula"]
    assert barra["formula_note"]
    assert "轉置" in barra["formula_note"]
    symbols = {item["symbol"]: item["meaning"] for item in barra["formula_symbols"]}
    assert "wᵀ" in symbols and "轉置" in symbols["wᵀ"]
    assert "N×K" in symbols["X"] and "K×N" in symbols["Xᵀ"]
    assert "K×K" in symbols["F"] and "N×N" in symbols["D"]
    assert "N×1" in barra["formula_hint"] and "轉置" in barra["formula_hint"]
    assert barra["concept"]
    assert "data_ready" in payload["readiness"]
    assert "model_validated" in payload["readiness"]


def test_model_worked_examples(client: TestClient) -> None:
    response = client.get("/api/models/reduced_barra_v1/worked-example")
    assert response.status_code == 200
    payload = response.json()
    example = payload["example"]
    assert example["kind"] == "factor"
    assert example["n_stocks"] > 0
    assert example["n_factors"] == len(example["factor_names"])
    assert len(example["factor_cov"]["values"]) == example["n_factors"]
    assert example["exposure_csv"].endswith(".csv")
    steps = example["steps"]
    assert steps["total_variance"] == pytest.approx(
        steps["factor_variance"] + steps["specific_variance"], abs=1e-8
    )
    assert steps["total_vol_monthly"] == pytest.approx(steps["total_variance"] ** 0.5, abs=1e-6)
    assert steps["factor_share"] + steps["specific_share"] == pytest.approx(1.0, abs=1e-5)

    ledoit = client.get("/api/models/ledoit_wolf/worked-example")
    assert ledoit.status_code == 200
    lw = ledoit.json()["example"]
    assert lw["kind"] == "ledoit_wolf"
    assert 0 <= lw["shrinkage"] <= 1
    assert lw["steps"]["lw_variance"] > 0

    historical = client.get("/api/models/historical_equal_weight/worked-example")
    assert historical.status_code == 200
    hist = historical.json()["example"]
    assert hist["kind"] == "historical"
    assert len(hist["monthly_returns"]) == hist["window_months"]
    assert len(hist["vector"]) == 4

    assert client.get("/api/models/not_a_model/worked-example").status_code == 404


def test_models_shell_has_tabs_and_worked_example(client: TestClient) -> None:
    script = client.get("/static/app.js").text
    for token in (
        "models-switcher",
        "model-tab",
        "model-symbols",
        "worked-formula-line",
        "worked-table",
        "worked-example",
        "matrix-figure",
        "matrix-svg",
        "data-matrix-zoom",
        "data-matrix-open",
        "matrix-modal",
        "matrix-tab-stage",
        "matrix-katex",
        "matrix-notes",
    ):
        assert token in script
    styles = client.get("/static/styles.css").text
    for token in (
        ".models-switcher",
        ".model-tab",
        ".worked-table",
        ".worked-result",
        ".matrix-figure",
        ".matrix-modal",
    ):
        assert token in styles
    assert "model-tab-top" not in script


def test_indicator_catalog(client: TestClient) -> None:
    response = client.get("/api/indicators/catalog")
    assert response.status_code == 200
    items = response.json()["items"]
    keys = {item["key"] for item in items}
    assert {"sma", "bollinger", "ema_clouds", "kd", "rsi", "macd", "volume_ma", "pivots"} == keys
    assert all("params" in item and "description" in item for item in items)


def test_code_viewer_and_draft(client: TestClient) -> None:
    view = client.get("/api/code/indicator/sma")
    assert view.status_code == 200
    assert "def sma" in view.json()["source"]
    assert view.json()["path"].endswith("src/indicators/technical.py")

    strategy = client.get("/api/code/strategy/sma_cross")
    assert strategy.status_code == 200
    assert "def generate_signals" in strategy.json()["source"]

    saved = client.post(
        "/api/code/indicator/sma/draft",
        json={"source": "def sma(values, window):\n    return values\n"},
    )
    assert saved.status_code == 200
    assert client.get("/api/code/indicator/sma").json()["draft"].startswith("def sma")
    deleted = client.delete("/api/code/indicator/sma/draft")
    assert deleted.status_code == 200
    assert client.get("/api/code/indicator/sma").json()["draft"] is None
    assert client.get("/api/code/indicator/nope").status_code == 404

    pine = client.get("/api/code/strategy/sma_cross", params={"language": "pine"})
    assert pine.status_code == 200
    assert "//@version=6" in pine.json()["source"]
    assert pine.json()["executable"] is False
    power = client.get(
        "/api/code/indicator/sma", params={"language": "powerlanguage"}
    )
    assert power.status_code == 200
    assert "Plot1" in power.json()["source"]

    saved_pine = client.post(
        "/api/code/strategy/sma_cross/draft",
        params={"language": "pine"},
        json={"source": "//@version=6\nstrategy('draft')"},
    )
    assert saved_pine.status_code == 200
    assert client.get(
        "/api/code/strategy/sma_cross", params={"language": "pine"}
    ).json()["draft"].startswith("//@version=6")
    client.delete(
        "/api/code/strategy/sma_cross/draft", params={"language": "pine"}
    )


def test_stock_events_and_fundamentals(client: TestClient) -> None:
    events = client.get(
        "/api/stocks/2330/events", params={"version": "pilot_v1_method"}
    )
    assert events.status_code == 200
    assert events.json()["items"]
    fundamentals = client.get(
        "/api/stocks/2330/fundamentals", params={"version": "pilot_v1_method"}
    )
    assert fundamentals.status_code == 200
    assert fundamentals.json()["revenue"]


def test_stock_page_has_no_forbidden_terms_or_single_stock_performance(
    client: TestClient,
) -> None:
    page = client.get("/stocks/2330", params={"version": "pilot_v1_method"})
    assert page.status_code == 200
    for label in ("技術分析", "基本資料", "財務分析", "近期事件", "研究脈絡", "指標設定", "波段高低"):
        assert label in page.text
    assert 'data-indicator-tab="ema_clouds"' in page.text
    assert 'data-indicator-section="ema_clouds"' in page.text
    assert page.text.index("技術分析") < page.text.index("基本資料") < page.text.index("財務分析")
    assert 'data-stock-tab="technical" class="active"' in page.text
    assert 'data-stock-volume' in page.text
    assert 'stock-indicator-bar' in page.text
    assert 'stock-chart-hud-head' in page.text
    assert 'stock-quick-search' in page.text
    assert "lightweight-charts.standalone.production.js" in page.text
    assert "/static/stock.js" in page.text
    assert "katex.min.js" in page.text
    script = client.get("/static/stock.js").text
    for label in ("稅負負擔", "利息負擔", "EBIT 利潤率", "權益乘數"):
        assert label in script
    for label in ("自選股", "ACCOUNT", "與大盤比較", "月／季／年線位置", "52 週新高／新低"):
        assert label in page.text
    embedded = client.get(
        "/stocks/2330", params={"version": "pilot_v1_method", "embed": 1}
    )
    assert 'class="embed"' in embedded.text
    payload = yaml.safe_load(
        (PROJECT_ROOT / "config" / "forbidden_terms.yaml").read_text(encoding="utf-8")
    )
    for term in payload.get("terms", []):
        assert term not in page.text
    assert "單檔 Sharpe" not in page.text


def test_stock_api_requires_admin(client: TestClient) -> None:
    anonymous = TestClient(app)
    assert anonymous.get("/api/stocks/2330/profile").status_code == 401
    assert anonymous.get("/stocks/2330", follow_redirects=False).status_code == 303
    assert client.get("/api/stocks/9999/profile").status_code == 404


def test_overview_payload(client: TestClient) -> None:
    response = client.get("/api/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["project"]["name"] == "tw-surp-flow"
    assert payload["decisions"]["total"] >= 20
    assert payload["tasks"]["total"] > 0
    actions = {item["key"]: item for item in payload["actions"]}
    assert actions["tests"]["available"] is True
    assert "ingest" in actions
    assert "main" in actions
    features = payload["features"]
    for key in (
        "stock",
        "history",
        "indicators",
        "strategies",
        "pipeline",
        "models",
        "risk",
        "universe",
        "actions",
        "config",
        "docs",
    ):
        assert key in features
    assert features["history"]["candidates"] > 0
    assert features["indicators"]["count"] > 0
    assert features["strategies"]["total"] > 0
    assert features["pipeline"]["nodes_total"] > 0
    assert features["models"]["count"] > 0
    assert features["risk"]["factors"] > 0
    assert features["universe"]["universe"] > 0
    assert features["actions"]["total"] == len(payload["actions"])
    assert features["config"]["pending"] == len(payload["pending_config"])
    assert features["docs"]["count"] > 0


def test_overview_feature_dashboard(client: TestClient) -> None:
    script = client.get("/static/app.js").text
    for label in (
        "overview-pulse",
        "feature-section",
        "feature-card",
        "feature-grid",
        "data-feature",
        "開啟研究報告",
        "開啟歷史資料",
        "開啟風險模型",
        "前往操作台",
    ):
        assert label in script
    styles = client.get("/static/styles.css").text
    for label in (
        ".overview-hero",
        ".overview-pulse",
        ".feature-section",
        ".feature-grid",
        ".feature-card",
        ".feature-progress",
    ):
        assert label in styles


def test_portfolio_and_platform_payloads(client: TestClient) -> None:
    portfolio = client.get("/api/portfolio")
    assert portfolio.status_code == 200
    payload = portfolio.json()
    assert payload["brand"]["name"] == "量化智研"
    assert payload["brand"]["english"] == "Quant Intelligence"
    assert len(payload["tracks"]) == 4
    assert {item["title"] for item in payload["tracks"]} >= {
        "AI Engineer",
        "Full Stack Developer",
        "Frontend / UX",
    }
    projects = {item["id"]: item for item in payload["projects"]}
    assert set(projects) == {"judgment", "mia", "quant"}
    assert all(item["approach"] and item["highlights"] for item in projects.values())
    assert len(payload["work_style"]) == 4

    platform = client.get("/api/platform")
    assert platform.status_code == 200
    platform_payload = platform.json()
    assert len(platform_payload["layers"]) == 6
    assert [node["label"] for node in platform_payload["flow"]][0] == "Sources"
    assert platform_payload["bi"]["tables"] == 8
    assert platform_payload["ai"]["queries"] > 0
    assert platform_payload["ai"]["metrics"]["graph"]["recall_at_3"] > 0


def test_ai_lab_payload_search_and_cypher(client: TestClient) -> None:
    response = client.get("/api/ai-lab")
    assert response.status_code == 200
    payload = response.json()
    assert payload["corpus"]["chunks"] > 0
    assert payload["corpus"]["nodes"] > 0
    assert payload["corpus"]["mentions"] > 0
    assert payload["corpus"]["queries"] > 0
    assert payload["cypher_stats"]["chunks"] == payload["corpus"]["chunks"]
    assert set(payload["metrics"]) == {"baseline", "graph"}
    for mode in ("baseline", "graph"):
        for metric in ("recall_at_3", "mrr", "ndcg_at_3"):
            assert 0.0 <= payload["metrics"][mode][metric] <= 1.0
    assert payload["cypher_preview"].startswith("//")
    assert "graph.cypher" in payload["cypher_download_url"]

    search = client.get(
        "/api/ai-lab/search",
        params={"q": "Power BI 星型模型包含哪些維度表與事實表？", "mode": "graph", "k": 3},
    )
    assert search.status_code == 200
    result = search.json()
    assert result["mode"] == "graph"
    assert result["results"][0]["id"] == "quant_bi"
    assert result["matched_entities"]

    baseline = client.get("/api/ai-lab/search", params={"q": "MIA EEG", "mode": "baseline"})
    assert baseline.status_code == 200
    assert baseline.json()["mode"] == "baseline"

    assert client.get("/api/ai-lab/search", params={"q": "  "}).status_code == 400
    assert client.get("/api/ai-lab/search", params={"q": "x", "mode": "other"}).status_code == 400

    cypher = client.get("/api/ai-lab/graph.cypher")
    assert cypher.status_code == 200
    assert "MERGE (n:Project" in cypher.text
    assert "MERGE (c:Chunk" in cypher.text
    assert "-[:MENTIONS]->" in cypher.text
    assert "CREATE CONSTRAINT" in cypher.text
    assert "attachment" in cypher.headers["content-disposition"]


def test_bi_payload_and_whitelisted_download(client: TestClient) -> None:
    response = client.get("/api/bi")
    assert response.status_code == 200
    payload = response.json()
    assert payload["all_checks_passed"] is True
    assert payload["totals"]["tables"] == 8
    assert payload["totals"]["dimensions"] == 3
    assert payload["totals"]["facts"] == 5
    assert payload["totals"]["rows"] > 0
    assert payload["totals"]["checks_passed"] == payload["totals"]["checks"]
    table_names = {table["name"] for table in payload["tables"]}
    assert {"dim_security", "dim_date", "dim_factor", "fact_surp_events"} <= table_names
    assert all(table["download_url"].startswith("/api/bi/download/") for table in payload["tables"])
    assert any(measure["expression"].startswith("SUM(") for measure in payload["dax_measures"])

    download = client.get("/api/bi/download/dim_security")
    assert download.status_code == 200
    assert "text/csv" in download.headers["content-type"]
    assert "stock_id" in download.text.splitlines()[0]
    assert client.get("/api/bi/download/unknown_table").status_code == 404
    assert client.get("/api/bi/download/..%2F..%2Fmanifest").status_code == 404


def test_config_payload(client: TestClient) -> None:
    response = client.get("/api/config")
    assert response.status_code == 200
    payload = response.json()
    assert "robustness" in payload["raw"]
    assert payload["raw"]["surp"]["sigma_floor"] == 0.10
    assert payload["pending"] == pending_config_paths(load_config())


def test_questions_payload(client: TestClient) -> None:
    response = client.get("/api/questions")
    assert response.status_code == 200
    payload = response.json()
    assert payload["items"]
    assert payload["counts"]["total"] == len(payload["items"])
    q1 = next(item for item in payload["items"] if item["id"] == "Q1")
    assert q1["status"] == "RESOLVED"


def test_tasks_payload(client: TestClient) -> None:
    response = client.get("/api/tasks")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] > 0
    assert payload["done"] >= 1
    assert any(section["items"] for section in payload["sections"])


def test_docs_payload_and_traversal(client: TestClient) -> None:
    index = client.get("/api/docs")
    assert index.status_code == 200
    assert {item["key"] for item in index.json()["items"]} >= {"spec", "tasks", "agents", "questions"}
    spec = client.get("/api/docs/spec")
    assert spec.status_code == 200
    assert "<h1" in spec.json()["html"]
    assert client.get("/api/docs/%2e%2e%2fetc%2fpasswd").status_code == 404


def test_research_payload(client: TestClient) -> None:
    response = client.get("/api/research")
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload["available"], bool)
    if payload["available"]:
        assert "headline" in payload["summary"]
        assert payload["report_html"]
        assert payload["version"]
        assert payload["versions"]
        assert payload["frozen"] is True


def test_versions_and_universe_payload(client: TestClient) -> None:
    versions = client.get("/api/versions").json()
    assert versions["default"] == "pilot_v1_method"
    assert any(item["version"] == "pilot_v0" and item["frozen"] for item in versions["items"])
    assert any(item["version"] == "pilot_v1_method" and item["frozen"] for item in versions["items"])

    response = client.get("/api/universe?version=pilot_v0")
    assert response.status_code == 200
    payload = response.json()
    assert payload["version"] == "pilot_v0"
    assert payload["meta"]["universe"] == 97
    assert payload["meta"]["current"] == 84
    assert payload["meta"]["delisted"] == 13
    assert len(payload["rows"]) == 97
    assert {"stock_id", "selection_reason", "selected_as_of", "q5_months", "q5_contribution"} <= set(
        payload["rows"][0]
    )
    assert payload["meta"]["q5_contribution_sum"] == pytest.approx(
        payload["meta"]["q5_contribution_total"], abs=1e-6
    )
    assert client.get("/api/universe?version=does_not_exist").status_code == 404


def test_pilot_universe_metadata_complete() -> None:
    frame = pd.read_csv(
        PROJECT_ROOT / "config" / "pilot_universe.csv",
        dtype={"stock_id": "string", "selected_as_of": "string"},
    )
    assert len(frame) == 97
    assert frame["selection_reason"].notna().all()
    assert frame["selected_as_of"].nunique() == 1
    assert set(frame["selection_reason"]) == {
        "industry_top2",
        "mktcap_top30",
        "random_mid",
        "delisted",
    }
    assert (frame["group"] == "current").sum() == 84
    assert (frame["group"] == "delisted").sum() == 13


def test_unknown_action_is_rejected(client: TestClient) -> None:
    response = client.post("/api/runs", json={"action": "rm -rf /"})
    assert response.status_code == 404


def test_job_manager_runs_echo(tmp_path) -> None:
    manager = JobManager(tmp_path)
    spec = ActionSpec(
        key="echo",
        label="Echo",
        description="test",
        command=(sys.executable, "-c", "print('hello-console')"),
        group="test",
    )
    job = manager.start(spec)
    deadline = time.time() + 10
    snapshot = job.snapshot(include_output=True)
    while time.time() < deadline:
        snapshot = job.snapshot(include_output=True)
        if snapshot["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.05)
    assert snapshot["status"] == "succeeded"
    assert "hello-console" in snapshot["output"]


def test_history_status_and_date_coverage(client: TestClient) -> None:
    response = client.get("/api/history/status", params={"query": "2330", "limit": 5})
    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["total"] >= 2000
    assert payload["filtered_total"] == 1
    row = payload["rows"][0]
    assert row["stock_id"] == "2330"
    assert row["last_price_date"] is not None
    assert row["last_price_date"] >= "2024-12-31"
    assert "status_group" in row
    assert "missing_start" in row and "missing_end" in row
    if row["status"] == "stale":
        assert row["missing_start"] is not None
        assert row["missing_start"] < row["missing_end"]

    missing = client.get("/api/history/status", params={"query": "1709"}).json()
    missing_row = missing["rows"][0]
    assert missing_row["status"] == "missing"
    assert missing_row["missing_start"] == "2011-01-03"
    assert missing_row["missing_end"] is not None
    script = client.get("/static/app.js").text
    assert "缺少範圍:" in script
    assert "history-preset-tip" in script
    assert "data-history-preset-tip" in script
    assert "HOVER_DELAY_MS = 100" in script

    day = client.get(
        "/api/history/status",
        params={"query": "2330", "day": "2024-12-31"},
    )
    assert day.status_code == 200
    covered = day.json()["rows"][0]
    assert covered["coverage_status"] == "complete"
    assert covered["coverage"]["price"] is True
    assert covered["coverage"]["revenue"] is True


def test_history_check_marks_stale_and_validates_update_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.setattr(history_api, "CHECK_PATH", tmp_path / "history_check.json")

    def fake_fetch(url: str):
        if "STOCK_DAY_ALL" in url:
            return [{"Date": "1151207"}]
        if "tpex_mainboard_daily_close_quotes" in url:
            return [{"Date": "1151208"}]
        if "t187ap05_L" in url:
            return [{"資料年月": "11510"}]
        raise AssertionError(url)

    monkeypatch.setattr(history_api, "_fetch_json", fake_fetch)
    checked = client.post("/api/history/check")
    assert checked.status_code == 200
    sources = checked.json()
    assert sources["twse_price_date"] == "2026-12-07"
    assert sources["tpex_price_date"] == "2026-12-08"
    assert sources["twse_revenue_month"] == "2026-10"

    status = client.get("/api/history/status", params={"query": "2330"}).json()
    row = status["rows"][0]
    assert row["status"] in {"stale", "latest"}
    assert row["expected_price_date"] == "2026-12-07"
    assert row["expected_revenue_month"] == "2026-10"
    if row["status"] == "stale":
        assert row["missing_end"] == "2026-12-07"

    invalid = client.post("/api/history/update", params={"limit": 0})
    assert invalid.status_code == 400


def test_history_priority_groups_and_preset_filter(client: TestClient) -> None:
    payload = client.get("/api/history/status", params={"limit": 1}).json()
    groups = payload["priority_groups"]
    assert groups["tw50"]["label"] == "台灣50群組"
    assert groups["tw50"]["count"] == 50
    assert groups["barra"]["label"] == "Barra-style 投組"
    assert groups["barra"]["count"] == 173
    assert groups["tw50"]["members"]

    tw50 = client.get(
        "/api/history/status", params={"preset": "tw50", "limit": 100}
    ).json()
    assert tw50["preset"] == "tw50"
    assert tw50["filtered_total"] == 50
    assert all("tw50" in row["priority_groups"] for row in tw50["rows"])

    barra = client.get(
        "/api/history/status", params={"preset": "barra", "limit": 200}
    ).json()
    assert barra["filtered_total"] == 173
    assert all("barra" in row["priority_groups"] for row in barra["rows"])

    invalid = client.get("/api/history/status", params={"preset": "nope"})
    assert invalid.status_code == 400


def test_history_missing_range_semantics() -> None:
    base = {
        "last_price": "2024-12-31",
        "last_institutional": "2024-12-31",
        "last_valuation": "2024-12-31",
        "last_revenue": "2024-12",
        "expected_price": "2026-12-24",
        "expected_revenue": "2026-11",
        "fallback_price_date": "2024-12-31",
        "fallback_revenue_month": "2024-12",
        "history_start": "2011-01-03",
        "listing_date": "1994-09-05",
    }
    assert history_api._missing_range(**base) == ("2025-01-01", "2026-12-24")

    no_data = {
        **base,
        "last_price": None,
        "last_institutional": None,
        "last_valuation": None,
        "last_revenue": None,
        "listing_date": "2021-04-12",
    }
    assert history_api._missing_range(**no_data) == ("2021-04-12", "2026-12-24")

    revenue_lag = {
        **base,
        "last_price": "2026-11-30",
        "last_institutional": "2026-11-30",
        "last_valuation": "2026-11-30",
        "last_revenue": "2026-09",
        "expected_price": "2026-11-30",
        "expected_revenue": "2026-11",
    }
    assert history_api._missing_range(**revenue_lag) == ("2026-10-01", "2026-11-30")

    complete = {
        **base,
        "last_price": "2024-12-31",
        "last_institutional": "2024-12-31",
        "last_valuation": "2024-12-31",
        "last_revenue": "2024-12",
        "expected_price": "2024-12-31",
        "expected_revenue": "2024-12",
    }
    assert history_api._missing_range(**complete) == (None, None)


def test_pipeline_eta_requires_measured_rate() -> None:
    result = _eta([], 100)
    assert result["measured"] is False
    assert result["stocks_per_hour"] is None
    assert result["eta_at"] is None
    measured = _eta(
        [
            {
                "pipeline": "fetch_full",
                "status": "succeeded",
                "counts": {"stocks_added": 10},
            }
        ],
        100,
    )
    assert measured["measured"] is True
    assert measured["stocks_per_hour"] == 10
