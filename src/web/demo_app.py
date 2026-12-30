"""Tier 1 Demo（8788）：唯讀、獨立入口、只讀 demo bundle。

不得 import `src.web.app`、`src.ingest` 或任何寫入模組。
Demo 只服務已生成、已驗證 manifest 的衍生結果；不讀 `data/clean`、不生成、不呼叫外部 API。
"""

from __future__ import annotations

import hashlib
import html
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import markdown
import uvicorn
import yaml
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEMO_CONFIG_PATH = PROJECT_ROOT / "config" / "demo.yaml"


def load_demo_config() -> dict[str, Any]:
    """讀取 demo 設定。"""
    payload = yaml.safe_load(DEMO_CONFIG_PATH.read_text(encoding="utf-8")) or {}
    demo = payload.get("demo", payload)
    if not isinstance(demo, dict):
        raise ValueError("config/demo.yaml 格式錯誤")
    return demo


def bundle_path(version: str | None = None, root: Path | None = None) -> Path:
    """解析 demo bundle 路徑。"""
    cfg = load_demo_config()
    target = str(version or cfg.get("bundle_version", "pilot_v1_method"))
    base = root if root is not None else PROJECT_ROOT / str(cfg.get("bundle_root", "reports/demo"))
    return base / target


def verify_manifest(path: Path) -> dict[str, Any]:
    """驗證 demo bundle 的檔案雜湊；失敗即拒絕啟動。"""
    manifest_path = path / "MANIFEST.json"
    if not manifest_path.is_file():
        raise ValueError("Demo bundle 缺少 MANIFEST.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files") or {}
    if not files:
        raise ValueError("Demo manifest 沒有檔案清單")
    root = path.resolve()
    for relative, expected in files.items():
        file_path = (root / str(relative)).resolve()
        if root not in file_path.parents:
            raise ValueError(f"Demo manifest 路徑跳脫：{relative}")
        if not file_path.is_file():
            raise ValueError(f"Demo bundle 缺少檔案：{relative}")
        digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
        if digest != expected:
            raise ValueError(f"Demo bundle 雜湊不符：{relative}")
    return manifest


def _load(path: Path, name: str) -> Any:
    target = path / f"{name}.json"
    return json.loads(target.read_text(encoding="utf-8"))


def create_demo_app(bundle_dir: Path | None = None) -> FastAPI:
    """建立唯讀 Demo app；測試可傳入暫存 bundle。"""
    path = bundle_dir or bundle_path()
    manifest = verify_manifest(path)
    meta = _load(path, "meta")
    headline = _load(path, "headline")
    pilot = _load(path, "pilot")
    robustness = _load(path, "robustness")
    multiple = _load(path, "multiple_testing")
    concentration = _load(path, "concentration")
    cases = _load(path, "cases")
    universe = _load(path, "universe")
    monthly = _load(path, "monthly_series")
    cards_payload = _load(path, "stock_cards") if (path / "stock_cards.json").is_file() else {"items": []}
    cards = list(cards_payload.get("items") or [])
    cards_by_id = {str(card.get("stock_id")): card for card in cards}
    report_md = (path / "demo_report.md").read_text(encoding="utf-8")

    app = FastAPI(
        title="量化智研 Quant Intelligence Demo",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.bundle_dir = path
    app.state.manifest = manifest

    @app.middleware("http")
    async def headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    @app.get("/api/meta")
    def api_meta() -> dict[str, Any]:
        return {**meta, "manifest": {"n_files": manifest.get("n_files"), "version": manifest.get("version")}}

    @app.get("/api/summary")
    def api_summary() -> dict[str, Any]:
        return {
            "meta": meta,
            "headline": headline,
            "pilot": pilot,
            "robustness": robustness,
            "multiple_testing": multiple,
            "concentration": concentration,
            "cases": cases,
            "comparison": _load(path, "comparison"),
        }

    @app.get("/api/universe")
    def api_universe() -> dict[str, Any]:
        return {"version": meta.get("version"), "items": universe, "count": len(universe)}

    @app.get("/api/performance")
    def api_performance() -> dict[str, Any]:
        return {"version": meta.get("version"), "series": monthly}

    @app.get("/api/cases")
    def api_cases() -> dict[str, Any]:
        return {"version": meta.get("version"), "items": cases}

    @app.get("/api/report")
    def api_report() -> dict[str, str]:
        return {"markdown": report_md}

    @app.get("/api/stock_cards")
    def api_stock_cards() -> dict[str, Any]:
        return {"version": meta.get("version"), "items": cards}

    def _card(code: str) -> dict[str, Any]:
        card = cards_by_id.get(str(code))
        if card is None:
            raise HTTPException(status_code=404, detail="研究卡不存在")
        return card

    @app.get("/stock_cards/{code}/json")
    def stock_card_json(code: str) -> Any:
        card = _card(code)
        return json.loads((path / str(card["json"])).read_text(encoding="utf-8"))

    @app.get("/stock_cards/{code}/pdf")
    def stock_card_pdf(code: str) -> FileResponse:
        card = _card(code)
        target = (path / str(card["pdf"])).resolve()
        if path.resolve() not in target.parents or not target.is_file():
            raise HTTPException(status_code=404, detail="研究卡 PDF 不存在")
        return FileResponse(target, media_type="application/pdf", filename=f"{code}_demo_card.pdf")

    @app.get("/stock_cards/{code}", response_class=HTMLResponse)
    def stock_card_page(code: str) -> HTMLResponse:
        card = _card(code)
        payload = json.loads((path / str(card["json"])).read_text(encoding="utf-8"))
        body = _stock_card_html(payload)
        return HTMLResponse(_page(f"{code} 研究卡", body))

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        return {"ok": True, "version": meta.get("version"), "tier": "Tier 1"}

    @app.get("/report", response_class=HTMLResponse)
    def report_page() -> HTMLResponse:
        body = markdown.markdown(
            report_md,
            extensions=["tables", "fenced_code", "sane_lists"],
            output_format="html5",
        )
        return HTMLResponse(_page("完整 Demo 報告", body))

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(_page("Tier 1 Demo", _dashboard(meta, headline, pilot, robustness, cases, cards)))

    return app


def _page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="color-scheme" content="dark" />
  <title>{html.escape(title)} · 量化智研 Quant Intelligence</title>
  <style>
    :root {{ color-scheme: dark; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; background: #070b10; color: #e6edf3;
      font: 15px/1.65 -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", sans-serif;
    }}
    main {{ max-width: 1040px; margin: 0 auto; padding: 42px 22px 60px; }}
    .brand {{ color: #5eead4; letter-spacing: .12em; font-size: 12px; font-weight: 700; }}
    h1 {{ font-size: 30px; margin: 10px 0 6px; }}
    h2 {{ font-size: 19px; margin-top: 34px; border-top: 1px solid #1f2a37; padding-top: 22px; }}
    p, li {{ color: #a8b3c1; }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin: 22px 0; }}
    .card {{ background: #0b1119; border: 1px solid #1f2a37; border-radius: 14px; padding: 16px; }}
    .card span {{ display: block; color: #64748b; font-size: 11px; letter-spacing: .05em; }}
    .card strong {{ display: block; margin-top: 6px; font-size: 22px; }}
    table {{ width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 13px; }}
    th, td {{ text-align: left; padding: 9px 8px; border-bottom: 1px solid #1f2a37; }}
    th {{ color: #64748b; font-weight: 500; }}
    td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    a {{ color: #5eead4; }}
    .banner {{ margin: 18px 0; padding: 12px 14px; border: 1px solid rgba(94,234,212,.22);
               border-radius: 10px; background: rgba(94,234,212,.06); color: #99f6e4; }}
    footer {{ margin-top: 40px; padding-top: 18px; border-top: 1px solid #1f2a37; color: #64748b; font-size: 11px; }}
    code {{ color: #5eead4; }}
  </style>
</head>
<body>
  <main>
    <div class="brand">QUANT INTELLIGENCE · 量化智研 · TIER 1 DEMO</div>
    {body}
    <footer>
      資料來源：FinMind（原始來源含臺灣證券交易所等）；僅呈現研究衍生結果。<br>
      本頁不構成投資建議，不提供原始序列下載或即時生成；研究卡 PDF 僅含衍生量。
    </footer>
  </main>
</body>
</html>"""


def _dashboard(
    meta: dict[str, Any],
    headline: dict[str, Any],
    pilot: dict[str, Any],
    robustness: list[dict[str, Any]],
    cases: list[dict[str, Any]],
    cards: list[dict[str, Any]] | None = None,
) -> str:
    cards = cards or []
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(row.get('version', '—')))}</td>"
        f"<td>{html.escape(str(row.get('status', '—')))}</td>"
        f"<td class='num'>{_pct(row.get('ann_return'))}</td>"
        "</tr>"
        for row in robustness
    )
    case_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(case.get('stock_id', '')))} {html.escape(str(case.get('name') or ''))}</td>"
        f"<td>{html.escape(str(case.get('revenue_month', '—')))}</td>"
        f"<td>{'正向' if case.get('winner') else '負向'}</td>"
        f"<td class='num'>{_pct(case.get('event_excess_vs_taiex'))}</td>"
        "</tr>"
        for case in cases
    )
    card_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(card.get('stock_id', '—')))}</td>"
        f"<td>{html.escape(str(card.get('as_of', '—')))}</td>"
        f"<td><a href='/stock_cards/{html.escape(str(card.get('stock_id', '')))}'>HTML</a></td>"
        f"<td><a href='/stock_cards/{html.escape(str(card.get('stock_id', '')))}/pdf'>PDF</a></td>"
        "</tr>"
        for card in cards
    )
    card_section = (
        f"<h2>研究卡（Tier 1 衍生量）</h2>"
        f"<table><thead><tr><th>股票</th><th>截止</th><th>HTML</th><th>PDF</th></tr></thead>"
        f"<tbody>{card_rows}</tbody></table>"
        if card_rows
        else ""
    )
    return f"""
    <div class="banner">Tier 1：只呈現處理後的研究衍生結果；
    原始價格、成交量、營收金額、法人張數與個股×月份面板不在 Demo 中。</div>
    <h1>營收驚喜 × 法人籌碼</h1>
    <p>版本 <code>{html.escape(str(meta.get('version', '—')))}</code>　·　
       宇宙 {html.escape(str(meta.get('universe', '—')))} 檔　·　
       期間 {html.escape(str(meta.get('sample_start', '—')))} – {html.escape(str(meta.get('sample_end', '—')))}</p>
    <div class="cards">
      <div class="card"><span>Q5 純多淨年化</span><strong>{_pct(headline.get('q5_net_ann'))}</strong></div>
      <div class="card"><span>Q5 超額 vs TAIEX</span><strong>{_pct(headline.get('q5_excess_taiex_ann'))}</strong></div>
      <div class="card"><span>Q5 alpha vs TAIEX</span><strong>{_pct(headline.get('q5_alpha_ann'))}</strong></div>
      <div class="card"><span>多空 50/50 淨年化</span><strong>{_pct(headline.get('long_short_net_ann'))}</strong></div>
    </div>
    <p>進場：{html.escape(str(pilot.get('entry_rule', '—')))}；{html.escape(str(pilot.get('holding_label', '—')))}。
       基準：{html.escape(str(pilot.get('benchmark', '—')))}。</p>
    <h2>穩健性 R1–R8</h2>
    <table><thead><tr><th>版本</th><th>狀態</th><th>年化</th></tr></thead><tbody>{rows}</tbody></table>
    <h2>個案（只列衍生超額）</h2>
    <table><thead><tr><th>股票</th><th>月份</th><th>結果</th><th>事件期相對 TAIEX</th></tr></thead>
    <tbody>{case_rows}</tbody></table>
    {card_section}
    <p><a href="/report">完整 Demo 報告 →</a></p>
    """


def _stock_card_html(payload: dict[str, Any]) -> str:
    """Render a demo card JSON as a simple read-only HTML page."""
    boundary = payload.get("data_boundary") or {}
    rows = [
        ("最新可得 SURP", _num(payload.get("surp"), 3, signed=True), f"月份 {payload.get('surp_month') or '—'}"),
        ("Q5 入選月數", str(payload.get("q5_months") or 0), "pilot 宇宙"),
        ("平均 SURP", _num(payload.get("avg_surp"), 3, signed=True), "Q5 入選月"),
        ("Q5 貢獻", _pct(payload.get("q5_contribution")), "組合層級，非本檔績效"),
        ("淨利率 TTM", _pct(payload.get("ttm_net_margin")), f"至 {payload.get('ttm_date') or '—'}"),
        ("ROE TTM", _pct(payload.get("ttm_roe")), "近四季"),
        ("負債比", _pct(payload.get("debt_ratio")), "總負債 ÷ 總資產"),
        ("PER 百分位", _pct(payload.get("pe_percentile")), "近 3 年位置"),
        ("PBR 百分位", _pct(payload.get("pbr_percentile")), "近 3 年位置"),
    ]
    cards = "".join(
        f"<div class='card'><span>{html.escape(label)}</span>"
        f"<strong>{html.escape(value)}</strong><small>{html.escape(note)}</small></div>"
        for label, value, note in rows
    )
    return f"""
    <div class="banner">Tier 1：只呈現衍生量；不含原始價格、營收金額、法人張數或 PER／PBR 原值。</div>
    <h1>{html.escape(str(payload.get('stock_id', '—')))} {html.escape(str(payload.get('name') or ''))}</h1>
    <p>{html.escape(str(payload.get('industry') or '—'))} · {html.escape(str(payload.get('market') or '—'))} ·
       截止 {html.escape(str(payload.get('as_of') or '最新'))}</p>
    <div class="cards">{cards}</div>
    <h2>資料邊界</h2>
    <ul>
      <li>{html.escape(str(boundary.get('holdout') or '—'))}</li>
      <li>{html.escape(str(boundary.get('research_window') or '—'))}</li>
      <li>{html.escape(str(boundary.get('announcement_dates') or '—'))}</li>
      <li>{html.escape(str(boundary.get('universe') or '—'))}</li>
      <li>本頁不是評等、目標價、買賣建議或投資建議。</li>
    </ul>
    <p><a href="/stock_cards/{html.escape(str(payload.get('stock_id', '')))}/pdf">下載 PDF →</a></p>
    """


def _num(value: Any, digits: int = 2, signed: bool = False) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    return f"{number:+.{digits}f}" if signed else f"{number:.{digits}f}"


def _pct(value: Any) -> str:
    try:
        return f"{float(value) * 100:+.1f}%"
    except (TypeError, ValueError):
        return "—"


def run() -> None:
    """啟動 Demo（僅限 loopback、8788）。"""
    cfg = load_demo_config()
    host = str(cfg.get("host", "127.0.0.1"))
    port = int(cfg.get("port", 8788))
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Demo 只允許綁定 loopback")
    path = bundle_path()
    verify_manifest(path)
    print(f"量化智研 Quant Intelligence Demo → http://{host}:{port}（{path.name}）", flush=True)
    uvicorn.run(create_demo_app(path), host=host, port=port, log_level="info")


app = create_demo_app()


if __name__ == "__main__":
    run()
