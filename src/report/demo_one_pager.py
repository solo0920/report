"""Tier-1 demo-safe one-page research card.

This generator runs on the local Tier-0 machine but writes only derived values:
SURP, Q5 participation, TTM ratios, valuation percentiles and data-boundary
notes.  It never writes raw prices, revenue amounts, flow lots, PER/PBR values
or return series.

The JSON is scanned against ``config/demo_forbidden_fields.yaml`` before the
bundle is considered valid.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import pandas as pd
import yaml

from src.config import PROJECT_ROOT
from src.report import fonts
from src.web import stocks


def _safe_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if pd.notna(number) else None


def _pct(value: Any, digits: int = 1, signed: bool = False) -> str:
    number = _safe_float(value)
    if number is None:
        return "—"
    return f"{number * 100:+.{digits}f}%" if signed else f"{number * 100:.{digits}f}%"


def _num(value: Any, digits: int = 2, signed: bool = False) -> str:
    number = _safe_float(value)
    if number is None:
        return "—"
    return f"{number:+.{digits}f}" if signed else f"{number:.{digits}f}"


def _percentile(values: list[float], latest: float | None) -> float | None:
    if latest is None or not values:
        return None
    return sum(1 for value in values if value <= latest) / len(values)


def _latest_surp(records: list[dict[str, Any]]) -> tuple[str | None, float | None]:
    for row in reversed(records):
        value = _safe_float(row.get("surp"))
        if value is not None:
            month = str(row.get("revenue_month") or "")[:7]
            return month, value
    return None, None


def _pilot_meta(code: str) -> dict[str, Any]:
    path = PROJECT_ROOT / "config" / "pilot_universe.csv"
    if not path.is_file():
        return {}
    frame = pd.read_csv(path, dtype={"stock_id": "string", "selected_as_of": "string"})
    rows = frame.loc[frame["stock_id"].astype(str) == str(code)]
    return {} if rows.empty else rows.iloc[0].to_dict()


def _market_label(value: Any) -> str:
    return {"twse": "上市", "tpex": "上櫃", "上市": "上市", "上櫃": "上櫃"}.get(str(value or ""), str(value or "—"))


def build_payload(code: str, version: str, as_of: str | None = None) -> dict[str, Any]:
    """Build the derived-only payload used for the demo card.

    ``as_of`` is a hard display cutoff.  When set to ``2024-12-31`` the card is
    aligned with the frozen research version and contains no 2025–2026 values.
    """
    profile = stocks.profile(code, version)
    financial = stocks.financials(code, version)
    fundamentals = stocks.fundamentals(code, version)
    meta = _pilot_meta(code)
    cutoff = str(as_of)[:10] if as_of else None

    records = [
        row
        for row in (financial.get("periods") or [])
        if cutoff is None or str(row.get("date") or "")[:10] <= cutoff
    ]
    latest = records[0] if records else {}
    ttm = {
        "date": latest.get("date"),
        "net_margin_ttm": latest.get("net_margin_ttm"),
        "operating_margin_ttm": latest.get("operating_margin_ttm"),
        "roe_ttm": latest.get("roe_ttm"),
        "eps_ttm": latest.get("eps_ttm"),
    }
    research = profile.get("research") or {}
    revenue_records = [
        row
        for row in (fundamentals.get("revenue") or [])
        if cutoff is None or str(row.get("revenue_month") or "")[:10] <= cutoff
    ]
    surp_month, surp = _latest_surp(revenue_records)

    valuation = [
        row
        for row in (fundamentals.get("valuation") or [])
        if cutoff is None or str(row.get("date") or "")[:10] <= cutoff
    ]
    pe_values = [value for row in valuation if (value := _safe_float(row.get("per"))) and value > 0]
    pbr_values = [value for row in valuation if (value := _safe_float(row.get("pbr"))) and value > 0]
    latest_pe = _safe_float(valuation[-1].get("per")) if valuation else None
    latest_pbr = _safe_float(valuation[-1].get("pbr")) if valuation else None

    return {
        "schema_version": 1,
        "demo_tier": 1,
        "as_of": cutoff,
        "stock_id": code,
        "name": profile.get("name"),
        "industry": profile.get("industry"),
        "market": _market_label(profile.get("market")),
        "group": profile.get("group"),
        "selection_reason": profile.get("selection_reason") or meta.get("selection_reason"),
        "selected_as_of": profile.get("selected_as_of") or meta.get("selected_as_of"),
        "surp_month": surp_month,
        "surp": surp,
        "q5_months": research.get("q5_months"),
        "avg_surp": research.get("avg_surp"),
        "q5_contribution": research.get("q5_contribution"),
        "ttm_date": ttm.get("date"),
        "ttm_net_margin": ttm.get("net_margin_ttm"),
        "ttm_operating_margin": ttm.get("operating_margin_ttm"),
        "ttm_roe": ttm.get("roe_ttm"),
        "debt_ratio": latest.get("debt_ratio"),
        "pe_percentile": _percentile(pe_values, latest_pe),
        "pbr_percentile": _percentile(pbr_values, latest_pbr),
        "data_boundary": {
            "holdout": (
                "2025–2026 僅描述性顯示，不進入研究驗證"
                if cutoff is None
                else "本卡截至 2024-12-31，不含 2025–2026"
            ),
            "research_window": "SURP／Q5 為 2013–2024 研究結果；TTM 比率含 2025–2026 描述性資料"
            if cutoff is None
            else "SURP／Q5／TTM 均在 2013–2024 研究窗口內",
            "announcement_dates": "財報公告日未逐檔驗證（Q29）",
            "universe": "pilot 97 檔，非完整上市櫃宇宙",
            "not_investment_advice": True,
        },
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source_note": "衍生量來自本機量化智研 Quant Intelligence 研究管線；不含原始價格、營收金額或法人張數。",
    }


def forbidden_fields() -> list[str]:
    path = PROJECT_ROOT / "config" / "demo_forbidden_fields.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [str(item) for item in payload.get("fields") or []]


def assert_demo_safe(payload: dict[str, Any]) -> None:
    """Reject any forbidden field name anywhere in the JSON tree."""
    forbidden = forbidden_fields()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if str(key) in forbidden:
                    raise ValueError(f"demo payload 含禁止欄位：{key}")
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(payload)


def _pdf_text(value: Any) -> str:
    text = str(value if value is not None else "—").replace("\n", " ").strip()
    return escape(" ".join(text.split()))


def render_pdf(payload: dict[str, Any]) -> bytes:
    """Render a one-page Tier-1 demo card."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font = fonts.register_pdf_font()
    ink = colors.HexColor("#0F172A")
    teal = colors.HexColor("#0F766E")
    muted = colors.HexColor("#64748B")
    faint = colors.HexColor("#94A3B8")
    rule = colors.HexColor("#CBD5E1")
    surface = colors.HexColor("#F1F5F9")

    styles = {
        "kicker": ParagraphStyle("kicker", fontName=font, fontSize=8, leading=11, textColor=teal, spaceAfter=4),
        "title": ParagraphStyle("title", fontName=font, fontSize=20, leading=26, textColor=ink, spaceAfter=4),
        "subtitle": ParagraphStyle("subtitle", fontName=font, fontSize=9, leading=13, textColor=muted),
        "h2": ParagraphStyle("h2", fontName=font, fontSize=10, leading=14, textColor=teal, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", fontName=font, fontSize=8.2, leading=12, textColor=colors.HexColor("#334155")),
        "small": ParagraphStyle("small", fontName=font, fontSize=6.8, leading=10, textColor=faint),
        "label": ParagraphStyle("label", fontName=font, fontSize=6.8, leading=9, textColor=muted),
        "value": ParagraphStyle("value", fontName=font, fontSize=14, leading=18, textColor=ink),
        "note": ParagraphStyle("note", fontName=font, fontSize=6.2, leading=8.5, textColor=faint),
    }

    cards = [
        ("最新可得 SURP", _num(payload.get("surp"), 3, True), f"月份 {payload.get('surp_month') or '—'}"),
        ("Q5 入選月數", str(payload.get("q5_months") or 0), "pilot 宇宙"),
        ("平均 SURP", _num(payload.get("avg_surp"), 3, True), "Q5 入選月"),
        ("Q5 貢獻", _pct(payload.get("q5_contribution"), 1, True), "組合層級，非本檔績效"),
        ("淨利率 TTM", _pct(payload.get("ttm_net_margin"), 1), f"至 {payload.get('ttm_date') or '—'}"),
        ("ROE TTM", _pct(payload.get("ttm_roe"), 1), "近四季"),
        ("負債比", _pct(payload.get("debt_ratio"), 1), "總負債 ÷ 總資產"),
        ("PER 百分位", _pct(payload.get("pe_percentile"), 0), "近 3 年位置，不是便宜／貴"),
        ("PBR 百分位", _pct(payload.get("pbr_percentile"), 0), "近 3 年位置"),
    ]
    rows: list[list[Any]] = []
    for index in range(0, len(cards), 3):
        chunk = cards[index : index + 3]
        while len(chunk) < 3:
            chunk.append(("", "", ""))
        rows.append(
            [
                [
                    Paragraph(_pdf_text(label), styles["label"]),
                    Paragraph(_pdf_text(value), styles["value"]),
                    Paragraph(_pdf_text(note), styles["note"]),
                ]
                for label, value, note in chunk
            ]
        )
    table = Table(rows, colWidths=[58 * mm, 58 * mm, 58 * mm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), surface),
                ("BOX", (0, 0), (-1, -1), 0.5, rule),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )

    boundary = payload.get("data_boundary") or {}
    story: list[Any] = [
        Spacer(1, 8 * mm),
        Paragraph("QUANT INTELLIGENCE · DEMO RESEARCH CARD", styles["kicker"]),
        Paragraph(f"{payload.get('stock_id')} {payload.get('name')}", styles["title"]),
        Paragraph(
            f"{payload.get('industry')} · {payload.get('market')} · Tier 1（衍生結果）",
            styles["subtitle"],
        ),
        Paragraph(
            f"研究宇宙：pilot 97 檔 · 入選原因 {payload.get('selection_reason') or '—'} · "
            f"基準日 {payload.get('selected_as_of') or '—'}",
            styles["small"],
        ),
        Spacer(1, 3 * mm),
        Paragraph("研究訊號與財務體質", styles["h2"]),
        table,
        Paragraph("資料邊界", styles["h2"]),
        Paragraph("• " + _pdf_text(boundary.get("holdout")), styles["body"]),
        Paragraph("• " + _pdf_text(boundary.get("research_window")), styles["body"]),
        Paragraph("• " + _pdf_text(boundary.get("announcement_dates")), styles["body"]),
        Paragraph("• " + _pdf_text(boundary.get("universe")), styles["body"]),
        Paragraph("• 本頁不含原始價格、營收金額、法人張數、PER／PBR 原值或個股報酬序列。", styles["body"]),
        Paragraph("• 本頁不是評等、目標價、買賣建議或投資建議。", styles["body"]),
        Spacer(1, 3 * mm),
        Paragraph(_pdf_text(payload.get("source_note")), styles["note"]),
        Paragraph("DEMO 模式 · 唯讀 · 非投資建議 · 不對外再散布原始資料", styles["note"]),
    ]

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title=f"{payload.get('stock_id')} {payload.get('name')} demo research card",
        author="量化智研 Quant Intelligence",
    )

    def decorate(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setStrokeColor(rule)
        canvas.setLineWidth(0.4)
        canvas.line(14 * mm, 12 * mm, A4[0] - 14 * mm, 12 * mm)
        canvas.setFont(font, 6)
        canvas.setFillColor(faint)
        canvas.drawString(14 * mm, 8 * mm, "DEMO · Tier 1 · 衍生結果 · 非投資建議")
        canvas.drawRightString(A4[0] - 14 * mm, 8 * mm, f"第 {document.page} 頁")
        canvas.restoreState()

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()


def write_bundle(code: str, version: str, output_dir: Path, *, as_of: str | None = None) -> dict[str, Any]:
    """Write demo card PDF/JSON and a manifest with the field-scan result."""
    payload = build_payload(code, version, as_of=as_of)
    assert_demo_safe(payload)
    target = output_dir.expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    pdf_path = target / "demo_card.pdf"
    json_path = target / "demo_card.json"
    pdf_path.write_bytes(render_pdf(payload))
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "demo_tier": 1,
        "as_of": payload.get("as_of"),
        "stock_id": code,
        "version": version,
        "generated_at": payload["generated_at"],
        "files": [pdf_path.name, json_path.name],
        "field_scan": "passed",
        "forbidden_fields": forbidden_fields(),
        "note": "Tier 1 衍生量；不含原始價格、營收金額、法人張數或 PER／PBR 原值。",
    }
    (target / "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="產生 Tier 1 demo-safe 一頁研究卡")
    parser.add_argument("--code", required=True)
    parser.add_argument("--version", default="pilot_v1_method")
    parser.add_argument("--as-of", default="", help="顯示截止日，例如 2024-12-31；預設最新")
    parser.add_argument("--output", default="", help="預設 reports/demo/stock_cards/<code>")
    args = parser.parse_args()
    output = Path(args.output) if args.output else PROJECT_ROOT / "reports" / "demo" / "stock_cards" / args.code
    manifest = write_bundle(args.code, args.version, output, as_of=args.as_of or None)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
