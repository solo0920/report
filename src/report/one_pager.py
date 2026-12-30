"""One-page stock memo built from an existing StockReport.

The memo is deliberately compact: six numbers, the change since the previous
frozen report, and the limitations that matter.  It is not a rating, target
price or investment recommendation.
"""

from __future__ import annotations

import argparse
import json
import re
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from src.report import fonts
from src.report.diff import diff_reports
from src.report.stock_report import (
    DEFAULT_SECTION_IDS,
    StockReport,
    data_version_label,
    freshness_rows,
    render_json,
)


def _section(report: StockReport, section_id: str) -> Any:
    return next((section for section in report.sections if section.id == section_id), None)


def _metrics(report: StockReport) -> dict[str, str]:
    values: dict[str, str] = {}
    for section in report.sections:
        for metric in section.metrics:
            values[metric.label] = metric.value
    return values


def _clean(value: Any) -> str:
    text = str(value or "—").replace("\n", " ").strip()
    return re.sub(r"\s+", " ", text)


def _pdf(value: Any) -> str:
    """Escape text for ReportLab Paragraph."""
    return escape(_clean(value))


DATASET_LABELS = {
    "price": "行情",
    "revenue": "月營收",
    "flows": "法人",
    "valuation": "估值",
    "financials": "財報",
}


def _changes(report: StockReport, previous: dict[str, Any] | None) -> list[str]:
    if previous is None:
        return ["尚無前一版可比較；這是第一份凍結版本。"]
    current = json.loads(render_json(report).decode("utf-8"))
    lines: list[str] = []

    old_as_of = previous.get("dataset_as_of") or {}
    new_as_of = current.get("dataset_as_of") or {}
    for key, label in DATASET_LABELS.items():
        before = old_as_of.get(key)
        after = new_as_of.get(key)
        if before != after and (before or after):
            lines.append(f"資料更新：{label} {before or '—'} → {after or '—'}")

    for item in diff_reports(previous, current).get("changes") or []:
        if item.get("kind") != "metric" or len(lines) >= 4:
            continue
        label = _clean(item.get("label")).split(" / ", 1)[-1]
        old = _clean(item.get("old"))
        new = _clean(item.get("new"))
        lines.append(f"{label}：{old} → {new}")

    if not lines:
        return ["與前一版沒有語意差異。"]
    return lines[:4]


def _limitations(report: StockReport) -> list[str]:
    lines: list[str] = []
    if report.stale_datasets:
        lines.append("資料落後：" + "、".join(report.stale_datasets) + "。相關數字不代表最新狀況。")
    lines.append("2025–2026 為最終 holdout；本頁僅描述性顯示，不進入研究驗證或模型選擇。")
    lines.append("財報公告日未逐檔驗證（Q29）；季度數字以期別結束日標示，不代表當時已公開。")
    lines.append("TAIEX 含本檔，超額報酬為描述性，不是 alpha；不提供單檔績效或回測曲線。")
    lines.append("本頁不是評等、目標價、買賣建議或投資建議。")
    return lines


def one_pager_markdown(report: StockReport, previous: dict[str, Any] | None = None) -> str:
    """Return a compact Markdown memo."""
    metrics = _metrics(report)
    lines = [
        f"# {report.stock_id} {report.name} · 一頁式研究摘要",
        "",
        f"- 生成時間：{report.generated_at}",
        f"- 最新資料：{report.data_as_of}",
        f"- 資料版本：{data_version_label(report)}",
        f"- 報告 ID：{report.report_id or '—'}",
        f"- 新鮮度計算日：{report.freshness_as_of or '—'}",
        "",
        "## 關鍵數字",
        "",
        "| 指標 | 數值 |",
        "|---|---:|",
    ]
    for label in (
        "最新收盤（還原）",
        "近 1 年報酬",
        "近 1 年超額",
        "最新可得月營收 YoY",
        "最新可得淨利率（TTM）",
        "ROE（TTM）",
        "EPS（TTM）",
        "最新 PER",
        "最新 PBR",
        "20 日外資",
        "20 日投信",
    ):
        if label in metrics:
            lines.append(f"| {label} | {metrics[label]} |")
    lines.extend(
        [
            "",
            "## 資料新鮮度",
            "",
            "| 資料集 | 最新 | 預期 | 落後 | 門檻 | 狀態 |",
            "|---|---|---|---:|---:|---|",
        ]
    )
    for row in freshness_rows(report):
        lines.append("| " + " | ".join(row) + " |")
    lines.extend(["", "## 本次變化", ""])
    lines.extend(f"- {line}" for line in _changes(report, previous))
    lines.extend(["", "## 限制", ""])
    lines.extend(f"- {line}" for line in _limitations(report))
    lines.extend(["", "---", "", report.source_note, "", report.disclaimer, ""])
    return "\n".join(lines)


def one_pager_pdf(report: StockReport, previous: dict[str, Any] | None = None) -> bytes:
    """Render a one-page A4 PDF using the vendored CJK font."""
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
        "value": ParagraphStyle("value", fontName=font, fontSize=13, leading=17, textColor=ink),
        "note": ParagraphStyle("note", fontName=font, fontSize=6.2, leading=8.5, textColor=faint),
    }

    metrics = _metrics(report)
    cards = [
        ("最新收盤（還原）", metrics.get("最新收盤（還原）", "—")),
        ("近 1 年報酬", metrics.get("近 1 年報酬", "—")),
        ("近 1 年超額", metrics.get("近 1 年超額", "—")),
        ("月營收 YoY", metrics.get("最新可得月營收 YoY", "—")),
        ("淨利率 TTM", metrics.get("最新可得淨利率（TTM）", "—")),
        ("ROE TTM", metrics.get("ROE（TTM）", "—")),
        ("EPS TTM", metrics.get("EPS（TTM）", "—")),
        ("PER / PBR", f"{metrics.get('最新 PER', '—')} / {metrics.get('最新 PBR', '—')}"),
        ("20 日外資 / 投信", f"{metrics.get('20 日外資', '—')} / {metrics.get('20 日投信', '—')}"),
    ]
    rows: list[list[Any]] = []
    for index in range(0, len(cards), 3):
        chunk = cards[index : index + 3]
        while len(chunk) < 3:
            chunk.append(("", ""))
        rows.append(
            [
                [
                    Paragraph(_pdf(label), styles["label"]),
                    Paragraph(_pdf(value), styles["value"]),
                ]
                for label, value in chunk
            ]
        )
    metric_table = Table(rows, colWidths=[58 * mm, 58 * mm, 58 * mm], hAlign="LEFT")
    metric_table.setStyle(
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

    fresh_rows = [[Paragraph(_pdf(value), styles["body"]) for value in row] for row in freshness_rows(report)]
    fresh_header = [Paragraph(label, styles["label"]) for label in ("資料集", "最新", "預期", "落後", "門檻", "狀態")]
    fresh_table = Table(
        [fresh_header] + fresh_rows,
        colWidths=[30 * mm, 26 * mm, 26 * mm, 24 * mm, 22 * mm, 46 * mm],
        hAlign="LEFT",
    )
    fresh_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.4, rule),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, rule),
                ("BACKGROUND", (0, 0), (-1, 0), surface),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )

    story: list[Any] = [
        Spacer(1, 6 * mm),
        Paragraph("QUANT INTELLIGENCE · ONE-PAGE MEMO", styles["kicker"]),
        Paragraph(f"{report.stock_id} {report.name}", styles["title"]),
        Paragraph(f"{report.industry} · {report.market} · 最新資料 {report.data_as_of}", styles["subtitle"]),
        Paragraph(
            f"資料版本 {data_version_label(report)} · 報告 ID {_pdf(report.report_id)[:16]}… · "
            f"新鮮度 {report.freshness_as_of}",
            styles["small"],
        ),
        Spacer(1, 3 * mm),
        Paragraph("關鍵數字", styles["h2"]),
        metric_table,
        Paragraph("資料新鮮度", styles["h2"]),
        fresh_table,
        Paragraph("本次變化", styles["h2"]),
    ]
    for item in _changes(report, previous):
        story.append(Paragraph("• " + _pdf(item), styles["body"]))
    story.append(Paragraph("限制", styles["h2"]))
    for item in _limitations(report):
        story.append(Paragraph("• " + _pdf(item), styles["body"]))
    story.extend(
        [
            Spacer(1, 2 * mm),
            Paragraph(_pdf(report.source_note), styles["note"]),
            Paragraph(_pdf(report.disclaimer), styles["note"]),
        ]
    )

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title=f"{report.stock_id} {report.name} 一頁式研究摘要",
        author="量化智研 Quant Intelligence",
    )

    def decorate(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setStrokeColor(rule)
        canvas.setLineWidth(0.4)
        canvas.line(14 * mm, 12 * mm, A4[0] - 14 * mm, 12 * mm)
        canvas.setFont(font, 6)
        canvas.setFillColor(faint)
        canvas.drawString(14 * mm, 8 * mm, f"{report.stock_id} {report.name} · 一頁式研究摘要 · 非投資建議")
        canvas.drawRightString(A4[0] - 14 * mm, 8 * mm, f"第 {document.page} 頁")
        canvas.restoreState()

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()


def write_one_pager(
    report: StockReport,
    output_dir: Path,
    *,
    previous: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Write ``one_pager.pdf`` and ``one_pager.md``; return their paths."""
    target = output_dir.expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    pdf_path = target / "one_pager.pdf"
    md_path = target / "one_pager.md"
    pdf_path.write_bytes(one_pager_pdf(report, previous))
    md_path.write_text(one_pager_markdown(report, previous), encoding="utf-8")
    return {"pdf": str(pdf_path), "markdown": str(md_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description="產生一頁式個股研究摘要")
    parser.add_argument("--code", required=True)
    parser.add_argument("--version", default="pilot_v1_method")
    parser.add_argument("--sections", default="")
    parser.add_argument("--previous", default="", help="前一版 report.json，用於本次變化")
    parser.add_argument("--output", default="", help="預設 reports/stock/onepager/<code>")
    args = parser.parse_args()

    from src.web.stock_report import build_stock_document

    sections = [item.strip() for item in args.sections.split(",") if item.strip()] or list(DEFAULT_SECTION_IDS)
    report = build_stock_document(
        args.code,
        sections,
        title=None,
        version=args.version,
        include_charts=False,
    )
    previous = json.loads(Path(args.previous).read_text(encoding="utf-8")) if args.previous else None
    output = Path(args.output) if args.output else Path("reports") / "stock" / "onepager" / args.code
    paths = write_one_pager(report, output, previous=previous)
    print(json.dumps({"report_id": report.report_id, **paths}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
