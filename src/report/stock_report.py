"""個股研究報告的文件模型與匯出工具。

這個模組只負責「把已整理好的章節內容排版成 PDF／Markdown／Excel／Word」，
不讀取任何資料檔。資料組裝在 `src.web.stock_report`，避免報告格式與資料源耦合。

個股報告的硬性限制：
- 不提供個股層級的風險調整績效、策略報酬或回測曲線。
- 不出現「買進」「賣出」「目標價」等字樣。
- 每個輸出都保留資料截至日、來源與非投資建議聲明。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from io import BytesIO
from typing import Any, Literal
from xml.sax.saxutils import escape

ReportFormat = Literal["pdf", "markdown", "xlsx", "docx"]


@dataclass(frozen=True)
class SectionSpec:
    """可勾選的報告章節。"""

    id: str
    title: str
    category: str
    description: str
    default: bool = True
    order: int = 0


@dataclass(frozen=True)
class Metric:
    """摘要數字卡。"""

    label: str
    value: str
    note: str = ""


@dataclass(frozen=True)
class ReportTable:
    """報告中的表格；所有值都已格式化成字串。"""

    title: str
    columns: list[str]
    rows: list[list[str]]
    note: str = ""
    align: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Chart:
    """PNG 圖表。aspect = 高 / 寬。"""

    title: str
    png: bytes
    caption: str = ""
    aspect: float = 0.46


@dataclass
class ReportSection:
    """一個已完成的報告章節。"""

    id: str
    title: str
    subtitle: str = ""
    paragraphs: list[str] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    tables: list[ReportTable] = field(default_factory=list)
    charts: list[Chart] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class StockReport:
    """一份個股研究報告。"""

    stock_id: str
    name: str
    industry: str
    market: str
    group: str
    title: str
    generated_at: str
    data_as_of: str
    version: str
    sections: list[ReportSection]
    source_note: str
    disclaimer: str

    @property
    def subtitle(self) -> str:
        parts = [f"{self.stock_id} {self.name}", self.industry, self.market]
        return " · ".join(part for part in parts if part)


SECTIONS: tuple[SectionSpec, ...] = (
    SectionSpec(
        "summary",
        "執行摘要",
        "摘要與公司",
        "自動彙整價格、營收、估值、財務與籌碼的關鍵數字。",
        True,
        10,
    ),
    SectionSpec(
        "overview",
        "公司基本資料與資料範圍",
        "摘要與公司",
        "掛牌市場、產業、研究宇宙狀態與各資料集涵蓋區間。",
        True,
        20,
    ),
    SectionSpec(
        "price",
        "股價與市場脈絡",
        "市場與量化",
        "還原價、長短期報酬、均線位置、52 週區間與相對大盤表現。",
        True,
        30,
    ),
    SectionSpec(
        "indicators",
        "技術指標數據",
        "市場與量化",
        "SMA、布林通道、KD、RSI、MACD 與成交量均線的最新描述性數值。",
        True,
        40,
    ),
    SectionSpec(
        "revenue",
        "月營收與 SURP",
        "財務與基本面",
        "月營收、年增率與研究管線的標準化營收驚喜（SURP）。",
        True,
        50,
    ),
    SectionSpec(
        "financials",
        "財務報告與會計報表分析",
        "財務與基本面",
        "損益、利潤率、ROE／ROA、DuPont、負債與現金流。",
        True,
        60,
    ),
    SectionSpec(
        "valuation",
        "估值分析",
        "財務與基本面",
        "PER、PBR、殖利率與自身歷史估值區間。",
        True,
        70,
    ),
    SectionSpec(
        "industry",
        "基本面與產業鏈上中下游股價表現",
        "財務與基本面",
        "同產業候選股的報酬、營收與估值對照；產業鏈位置需另備可驗證對照表。",
        True,
        80,
    ),
    SectionSpec(
        "flows",
        "籌碼面與法人買賣超",
        "籌碼",
        "外資與投信的近期淨買賣超、占成交量比例與累計序列。",
        True,
        90,
    ),
    SectionSpec(
        "strategies",
        "指標數據與歷史回測排名策略",
        "市場與量化",
        "pilot 宇宙組合層級的策略排名，以及本檔目前訊號狀態。",
        True,
        100,
    ),
    SectionSpec(
        "events",
        "近期事件時間軸",
        "事件與展望",
        "月營收保守估計日、開盤漲跌停、爆量與下市事件。",
        False,
        110,
    ),
    SectionSpec(
        "swot",
        "長期展望與 SWOT",
        "事件與展望",
        "由可驗證描述統計產生的優勢、弱勢、機會與威脅清單，不是預測。",
        True,
        120,
    ),
    SectionSpec(
        "data_quality",
        "資料涵蓋、來源與限制",
        "附錄",
        "各資料集起訖、筆數、缺口與 holdout 隔離說明。",
        True,
        130,
    ),
    SectionSpec(
        "disclaimer",
        "免責聲明",
        "附錄",
        "研究用途、非投資建議與個股績效限制。固定附上。",
        True,
        140,
    ),
)

SECTION_BY_ID = {section.id: section for section in SECTIONS}
DEFAULT_SECTION_IDS = [section.id for section in SECTIONS if section.default]
REQUIRED_SECTION_IDS = {"disclaimer"}

FORMATS: tuple[dict[str, str], ...] = (
    {"key": "pdf", "label": "PDF", "extension": "pdf", "media_type": "application/pdf"},
    {
        "key": "markdown",
        "label": "Markdown",
        "extension": "md",
        "media_type": "text/markdown; charset=utf-8",
    },
    {
        "key": "xlsx",
        "label": "Excel",
        "extension": "xlsx",
        "media_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    },
    {
        "key": "docx",
        "label": "Word",
        "extension": "docx",
        "media_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    },
)
FORMAT_BY_KEY = {item["key"]: item for item in FORMATS}


def section_catalog() -> list[dict[str, Any]]:
    """回傳前端 checklist 所需的章節清單。"""
    return [
        {
            "id": section.id,
            "title": section.title,
            "category": section.category,
            "description": section.description,
            "default": section.default,
            "required": section.id in REQUIRED_SECTION_IDS,
        }
        for section in sorted(SECTIONS, key=lambda item: item.order)
    ]


def presets() -> list[dict[str, Any]]:
    """常用章節組合。"""
    return [
        {
            "key": "core",
            "label": "核心研究報告",
            "sections": [
                "summary",
                "overview",
                "price",
                "revenue",
                "financials",
                "valuation",
                "flows",
                "swot",
                "data_quality",
                "disclaimer",
            ],
        },
        {
            "key": "financial",
            "label": "財務深度",
            "sections": [
                "summary",
                "overview",
                "revenue",
                "financials",
                "valuation",
                "industry",
                "data_quality",
                "disclaimer",
            ],
        },
        {
            "key": "quant",
            "label": "量化與籌碼",
            "sections": [
                "summary",
                "price",
                "indicators",
                "flows",
                "strategies",
                "data_quality",
                "disclaimer",
            ],
        },
        {
            "key": "full",
            "label": "完整章節",
            "sections": [section.id for section in sorted(SECTIONS, key=lambda item: item.order)],
        },
    ]


def normalize_sections(values: list[str] | None) -> list[str]:
    """驗證並排序章節；未知章節丟 400，免責聲明固定保留。"""
    if not values:
        return list(DEFAULT_SECTION_IDS)
    unknown = sorted({str(value) for value in values} - set(SECTION_BY_ID))
    if unknown:
        raise ValueError(f"未知章節：{', '.join(unknown)}")
    selected = {str(value) for value in values} | REQUIRED_SECTION_IDS
    return [section.id for section in sorted(SECTIONS, key=lambda item: item.order) if section.id in selected]


def report_filename(report: StockReport, extension: str) -> str:
    """產生可讀的中文檔名；同時提供 ASCII fallback。"""
    name = re.sub(r"[\\/:*?\"<>|\s]+", "", report.name or "")
    name = name[:24] or report.stock_id
    stamp = datetime.now().strftime("%Y%m%d")
    return f"{report.stock_id}_{name}_研究報告_{stamp}.{extension}"


def ascii_filename(report: StockReport, extension: str) -> str:
    """HTTP header 的 ASCII fallback。"""
    return f"stock_{report.stock_id}_report_{datetime.now():%Y%m%d}.{extension}"


def flatten_text(report: StockReport) -> str:
    """把報告內容攤平成純文字，供禁用詞與敏感性檢查。"""
    parts: list[str] = [
        report.title,
        report.subtitle,
        report.source_note,
        report.disclaimer,
    ]
    for section in report.sections:
        parts.extend([section.title, section.subtitle, *section.paragraphs, *section.bullets])
        parts.extend(metric.label + " " + metric.value + " " + metric.note for metric in section.metrics)
        for table in section.tables:
            parts.extend([table.title, " ".join(table.columns), table.note])
            parts.extend(" ".join(row) for row in table.rows)
        parts.extend(chart.title + " " + chart.caption for chart in section.charts)
        parts.extend(section.notes)
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Markdown


def _md_cell(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", "<br>")


def render_markdown(report: StockReport) -> bytes:
    """輸出 Markdown。"""
    lines: list[str] = [
        f"# {report.title}",
        "",
        f"**{report.subtitle}**",
        "",
        f"- 生成時間：{report.generated_at}",
        f"- 資料截至：{report.data_as_of}",
        f"- 結果版本：{report.version}",
        f"- 文件性質：{report.source_note}",
        "",
        "## 目錄",
        "",
    ]
    for index, section in enumerate(report.sections, start=1):
        lines.append(f"{index}. {section.title}")
    lines.extend(["", "---", ""])
    for index, section in enumerate(report.sections, start=1):
        lines.extend([f"## {index}. {section.title}", ""])
        if section.subtitle:
            lines.extend([f"_{section.subtitle}_", ""])
        for paragraph in section.paragraphs:
            lines.extend([paragraph, ""])
        if section.metrics:
            lines.extend(["| 指標 | 數值 | 說明 |", "|---|---:|---|"])
            for metric in section.metrics:
                lines.append(f"| {_md_cell(metric.label)} | {_md_cell(metric.value)} | {_md_cell(metric.note)} |")
            lines.append("")
        for bullet in section.bullets:
            lines.append(f"- {bullet}")
        if section.bullets:
            lines.append("")
        for table in section.tables:
            lines.extend([f"### {table.title}", ""])
            lines.append("| " + " | ".join(_md_cell(column) for column in table.columns) + " |")
            aligns = table.align or ["left"] * len(table.columns)
            marker = []
            for align in aligns:
                marker.append("---:" if align == "right" else "---")
            lines.append("| " + " | ".join(marker) + " |")
            for row in table.rows:
                lines.append("| " + " | ".join(_md_cell(value) for value in row) + " |")
            lines.append("")
            if table.note:
                lines.extend([f"> 註：{table.note}", ""])
        for chart in section.charts:
            lines.extend(
                [
                    f"### {chart.title}",
                    "",
                    f"> 圖表（{chart.caption or chart.title}）請下載 PDF 或 Word 版本觀看。",
                    "",
                ]
            )
        for note in section.notes:
            lines.extend([f"> 註：{note}", ""])
        lines.extend(["---", ""])
    lines.extend(
        [
            "## 資料來源與聲明",
            "",
            report.source_note,
            "",
            report.disclaimer,
            "",
        ]
    )
    return "\n".join(lines).encode("utf-8")


# ---------------------------------------------------------------------------
# PDF

_TEAL = "#0F766E"
_DARK = "#0F172A"
_MUTED = "#64748B"
_FAINT = "#94A3B8"
_LINE = "#CBD5E1"
_SURFACE = "#F1F5F9"


def _rgb(hex_color: str) -> tuple[float, float, float]:
    value = hex_color.lstrip("#")
    return tuple(int(value[index : index + 2], 16) / 255.0 for index in (0, 2, 4))  # type: ignore[return-value]


def _register_pdf_font() -> str:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont

    name = "STSong-Light"
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(name))
    return name


def _pdf_styles() -> dict[str, Any]:
    from reportlab.lib.styles import ParagraphStyle

    font = _register_pdf_font()
    return {
        "font": font,
        "cover_kicker": ParagraphStyle(
            "cover_kicker",
            fontName=font,
            fontSize=9,
            leading=13,
            textColor=_rgb(_TEAL),
            spaceAfter=8,
        ),
        "cover_title": ParagraphStyle(
            "cover_title",
            fontName=font,
            fontSize=25,
            leading=34,
            textColor=_rgb(_DARK),
            spaceAfter=8,
        ),
        "cover_subtitle": ParagraphStyle(
            "cover_subtitle",
            fontName=font,
            fontSize=12,
            leading=19,
            textColor=_rgb(_MUTED),
        ),
        "h1": ParagraphStyle(
            "h1",
            fontName=font,
            fontSize=15,
            leading=21,
            textColor=_rgb(_TEAL),
            spaceBefore=16,
            spaceAfter=8,
        ),
        "h2": ParagraphStyle(
            "h2",
            fontName=font,
            fontSize=10.5,
            leading=15,
            textColor=_rgb(_DARK),
            spaceBefore=9,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "body",
            fontName=font,
            fontSize=9,
            leading=15,
            textColor=_rgb("#334155"),
            spaceAfter=5,
        ),
        "small": ParagraphStyle(
            "small",
            fontName=font,
            fontSize=7.5,
            leading=11.5,
            textColor=_rgb(_MUTED),
            spaceAfter=3,
        ),
        "cell": ParagraphStyle(
            "cell",
            fontName=font,
            fontSize=7,
            leading=10,
            textColor=_rgb("#334155"),
        ),
        "cell_right": ParagraphStyle(
            "cell_right",
            fontName=font,
            fontSize=7,
            leading=10,
            textColor=_rgb("#334155"),
            alignment=2,
        ),
        "cell_head": ParagraphStyle(
            "cell_head",
            fontName=font,
            fontSize=7,
            leading=10,
            textColor=(1, 1, 1),
        ),
        "cell_head_right": ParagraphStyle(
            "cell_head_right",
            fontName=font,
            fontSize=7,
            leading=10,
            textColor=(1, 1, 1),
            alignment=2,
        ),
        "metric": ParagraphStyle(
            "metric",
            fontName=font,
            fontSize=7,
            leading=10,
            textColor=_rgb(_MUTED),
        ),
        "metric_value": ParagraphStyle(
            "metric_value",
            fontName=font,
            fontSize=12,
            leading=16,
            textColor=_rgb(_DARK),
        ),
        "metric_note": ParagraphStyle(
            "metric_note",
            fontName=font,
            fontSize=6.5,
            leading=9,
            textColor=_rgb(_FAINT),
        ),
    }


def _pdf_metric_table(metrics: list[Metric], styles: dict[str, Any]) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph, Table, TableStyle

    cells = []
    for metric in metrics:
        cells.append(
            [
                Paragraph(escape(metric.label), styles["metric"]),
                Paragraph(escape(metric.value), styles["metric_value"]),
                Paragraph(escape(metric.note), styles["metric_note"]),
            ]
        )
    rows: list[list[Any]] = []
    for index in range(0, len(cells), 3):
        chunk = cells[index : index + 3]
        while len(chunk) < 3:
            chunk.append("")
        rows.append(chunk)
    table = Table(rows, colWidths=[163, 163, 163], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(_SURFACE)),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(_LINE)),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _pdf_data_table(table: ReportTable, styles: dict[str, Any], width: float) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph, Table, TableStyle

    aligns = table.align or ["left"] * len(table.columns)
    head = [
        Paragraph(
            escape(column),
            styles["cell_head_right"] if align == "right" else styles["cell_head"],
        )
        for column, align in zip(table.columns, aligns, strict=True)
    ]
    rows: list[list[Any]] = [head]
    for row in table.rows:
        cells = []
        for value, align in zip(row, aligns, strict=True):
            cells.append(
                Paragraph(
                    escape(str(value)),
                    styles["cell_right"] if align == "right" else styles["cell"],
                )
            )
        rows.append(cells)
    columns = max(1, len(table.columns))
    col_width = width / columns
    pdf_table = Table(rows, colWidths=[col_width] * columns, repeatRows=1, hAlign="LEFT")
    commands: list[tuple[Any, ...]] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(_DARK)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor(_LINE)),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for index in range(1, len(rows)):
        if index % 2 == 0:
            commands.append(("BACKGROUND", (0, index), (-1, index), colors.HexColor("#F8FAFC")))
    pdf_table.setStyle(TableStyle(commands))
    return pdf_table


def render_pdf(report: StockReport) -> bytes:
    """輸出 A4 PDF；使用 ReportLab 內建 CID 中文字型。"""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Image,
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    buffer = BytesIO()
    styles = _pdf_styles()
    page_width, page_height = A4
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title=report.title,
        author="SURP × Flow 研究控制台",
        subject=f"{report.stock_id} {report.name} 個股研究報告",
        creator="SURP × Flow",
    )
    story: list[Any] = []
    story.append(Spacer(1, 27 * mm))
    story.append(Paragraph("SURP × FLOW · 個股研究報告", styles["cover_kicker"]))
    story.append(Paragraph(escape(report.title), styles["cover_title"]))
    story.append(Paragraph(escape(report.subtitle), styles["cover_subtitle"]))
    story.append(Spacer(1, 12 * mm))
    meta_rows = [
        ["生成時間", report.generated_at],
        ["資料截至", report.data_as_of],
        ["結果版本", report.version],
        ["產業 / 市場", f"{report.industry or '—'} / {report.market}"],
        ["文件性質", report.source_note],
    ]
    meta = Table(
        [
            [Paragraph(escape(key), styles["small"]), Paragraph(escape(value), styles["body"])]
            for key, value in meta_rows
        ],
        colWidths=[30 * mm, 130 * mm],
        hAlign="LEFT",
    )
    meta.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor(_LINE)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta)
    story.append(Spacer(1, 9 * mm))
    story.append(Paragraph("報告章節", styles["h2"]))
    contents = [f"{index}. {section.title}" for index, section in enumerate(report.sections, start=1)]
    story.append(
        Table(
            [[Paragraph(escape(line), styles["body"])] for line in contents],
            colWidths=[160 * mm],
            hAlign="LEFT",
            style=TableStyle(
                [
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 1),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                ]
            ),
        )
    )
    story.append(Spacer(1, 8 * mm))
    story.append(
        Table(
            [[Paragraph(escape(report.disclaimer), styles["small"])]],
            colWidths=[160 * mm],
            hAlign="LEFT",
            style=TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(_SURFACE)),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(_LINE)),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]
            ),
        )
    )
    story.append(PageBreak())

    content_width = page_width - 36 * mm
    for index, section in enumerate(report.sections, start=1):
        story.append(Paragraph(f"{index}. {escape(section.title)}", styles["h1"]))
        if section.subtitle:
            story.append(Paragraph(escape(section.subtitle), styles["small"]))
        for paragraph in section.paragraphs:
            story.append(Paragraph(escape(paragraph), styles["body"]))
        if section.metrics:
            story.append(Spacer(1, 3 * mm))
            story.append(_pdf_metric_table(section.metrics, styles))
            story.append(Spacer(1, 2 * mm))
        for bullet in section.bullets:
            story.append(Paragraph(f"• {escape(bullet)}", styles["body"]))
        for table in section.tables:
            story.append(Paragraph(escape(table.title), styles["h2"]))
            story.append(_pdf_data_table(table, styles, content_width))
            if table.note:
                story.append(Paragraph(f"註：{escape(table.note)}", styles["small"]))
            story.append(Spacer(1, 2 * mm))
        for chart in section.charts:
            story.append(Paragraph(escape(chart.title), styles["h2"]))
            image_width = content_width
            image_height = image_width * max(0.18, min(chart.aspect, 0.8))
            story.append(Image(BytesIO(chart.png), width=image_width, height=image_height))
            if chart.caption:
                story.append(Paragraph(escape(chart.caption), styles["small"]))
            story.append(Spacer(1, 2 * mm))
        for note in section.notes:
            story.append(Paragraph(f"註：{escape(note)}", styles["small"]))
        story.append(Spacer(1, 2 * mm))

    def decorate(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor(_LINE))
        canvas.setLineWidth(0.4)
        canvas.line(18 * mm, page_height - 14 * mm, page_width - 18 * mm, page_height - 14 * mm)
        canvas.setFont(styles["font"], 6.5)
        canvas.setFillColor(colors.HexColor(_FAINT))
        canvas.drawString(18 * mm, page_height - 12 * mm, f"{report.stock_id} {report.name} · {report.title}")
        canvas.drawRightString(page_width - 18 * mm, 11 * mm, f"第 {document.page} 頁")
        canvas.drawString(18 * mm, 11 * mm, f"資料截至 {report.data_as_of} · 研究用途")
        canvas.restoreState()

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Word


def _docx_set_cell_shading(cell: Any, color: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), color.lstrip("#"))
    properties.append(shading)


def _docx_set_cell_text(
    cell: Any, text: str, *, bold: bool = False, color: str | None = None, size: float = 7.5
) -> None:
    from docx.shared import Pt, RGBColor

    cell.text = ""
    paragraph = cell.paragraphs[0]
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor(*[int(color[index : index + 2], 16) for index in (1, 3, 5)])
    paragraph.paragraph_format.space_before = Pt(1)
    paragraph.paragraph_format.space_after = Pt(1)


def _docx_set_repeat_table_header(row: Any) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    properties = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    properties.append(header)


def _docx_page_number(paragraph: Any) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = "PAGE"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instruction)
    run._r.append(end)


def render_docx(report: StockReport) -> bytes:
    """輸出 Word 文件。"""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(1.8)
    section.bottom_margin = Cm(1.8)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)

    normal = document.styles["Normal"]
    normal.font.name = "Heiti TC"
    normal.font.size = Pt(9.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Heiti TC")
    normal.paragraph_format.line_spacing = 1.35
    normal.paragraph_format.space_after = Pt(4)

    for name, size, color in (
        ("Title", 24, _DARK),
        ("Heading 1", 15, _TEAL),
        ("Heading 2", 11, _DARK),
    ):
        style = document.styles[name]
        style.font.name = "Heiti TC"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor(*[int(color[index : index + 2], 16) for index in (1, 3, 5)])
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Heiti TC")
        style.paragraph_format.space_before = Pt(10 if name != "Title" else 0)
        style.paragraph_format.space_after = Pt(4)

    title = document.add_paragraph(style="Title")
    run = title.add_run(report.title)
    run.font.size = Pt(24)
    subtitle = document.add_paragraph()
    subtitle_run = subtitle.add_run(report.subtitle)
    subtitle_run.font.size = Pt(11)
    subtitle_run.font.color.rgb = RGBColor(100, 116, 139)
    document.add_paragraph()

    meta = document.add_table(rows=0, cols=2)
    meta.style = "Table Grid"
    for key, value in (
        ("生成時間", report.generated_at),
        ("資料截至", report.data_as_of),
        ("結果版本", report.version),
        ("產業 / 市場", f"{report.industry or '—'} / {report.market}"),
        ("文件性質", report.source_note),
    ):
        cells = meta.add_row().cells
        _docx_set_cell_text(cells[0], key, bold=True, size=8)
        _docx_set_cell_text(cells[1], value, size=8)
        _docx_set_cell_shading(cells[0], _SURFACE)

    document.add_paragraph()
    document.add_heading("報告章節", level=2)
    for index, item in enumerate(report.sections, start=1):
        paragraph = document.add_paragraph(f"{index}. {item.title}")
        paragraph.paragraph_format.space_after = Pt(1)
    document.add_paragraph()
    disclaimer = document.add_paragraph(report.disclaimer)
    disclaimer.paragraph_format.left_indent = Cm(0.2)
    disclaimer.paragraph_format.right_indent = Cm(0.2)
    document.add_page_break()

    for index, item in enumerate(report.sections, start=1):
        document.add_heading(f"{index}. {item.title}", level=1)
        if item.subtitle:
            paragraph = document.add_paragraph(item.subtitle)
            paragraph.runs[0].font.size = Pt(8)
            paragraph.runs[0].font.color.rgb = RGBColor(100, 116, 139)
        for text in item.paragraphs:
            document.add_paragraph(text)
        if item.metrics:
            metric_table = document.add_table(rows=0, cols=3)
            metric_table.style = "Table Grid"
            for offset in range(0, len(item.metrics), 3):
                cells = metric_table.add_row().cells
                for position, metric in enumerate(item.metrics[offset : offset + 3]):
                    cell = cells[position]
                    cell.text = ""
                    label = cell.paragraphs[0]
                    label_run = label.add_run(metric.label)
                    label_run.font.size = Pt(7)
                    label_run.font.color.rgb = RGBColor(100, 116, 139)
                    value_paragraph = cell.add_paragraph()
                    value_run = value_paragraph.add_run(metric.value)
                    value_run.font.size = Pt(12)
                    value_run.bold = True
                    note_paragraph = cell.add_paragraph()
                    note_run = note_paragraph.add_run(metric.note)
                    note_run.font.size = Pt(6.5)
                    note_run.font.color.rgb = RGBColor(148, 163, 184)
            document.add_paragraph()
        for bullet in item.bullets:
            document.add_paragraph(bullet, style="List Bullet")
        for table in item.tables:
            document.add_heading(table.title, level=2)
            columns = len(table.columns)
            docx_table = document.add_table(rows=1, cols=columns)
            docx_table.style = "Table Grid"
            header = docx_table.rows[0]
            _docx_set_repeat_table_header(header)
            aligns = table.align or ["left"] * columns
            for position, column in enumerate(table.columns):
                cell = header.cells[position]
                _docx_set_cell_text(cell, column, bold=True, color="#FFFFFF", size=7)
                _docx_set_cell_shading(cell, _DARK)
                if aligns[position] == "right":
                    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            for row in table.rows:
                cells = docx_table.add_row().cells
                for position, value in enumerate(row):
                    _docx_set_cell_text(cells[position], str(value), size=7)
                    if aligns[position] == "right":
                        cells[position].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if table.note:
                note = document.add_paragraph(f"註：{table.note}")
                note.runs[0].font.size = Pt(7)
                note.runs[0].font.color.rgb = RGBColor(100, 116, 139)
            document.add_paragraph()
        for chart in item.charts:
            document.add_heading(chart.title, level=2)
            document.add_picture(BytesIO(chart.png), width=Cm(16.5))
            if chart.caption:
                caption = document.add_paragraph(chart.caption)
                caption.runs[0].font.size = Pt(7)
                caption.runs[0].font.color.rgb = RGBColor(100, 116, 139)
        for note in item.notes:
            paragraph = document.add_paragraph(f"註：{note}")
            paragraph.runs[0].font.size = Pt(7)
            paragraph.runs[0].font.color.rgb = RGBColor(100, 116, 139)
        document.add_paragraph()

    footer = document.sections[0].footer
    footer_paragraph = footer.paragraphs[0]
    footer_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer_run = footer_paragraph.add_run(f"SURP × Flow 研究控制台 · 資料截至 {report.data_as_of} · 第 ")
    footer_run.font.size = Pt(7)
    footer_run.font.color.rgb = RGBColor(148, 163, 184)
    _docx_page_number(footer_paragraph)
    footer_end = footer_paragraph.add_run(" 頁")
    footer_end.font.size = Pt(7)
    footer_end.font.color.rgb = RGBColor(148, 163, 184)

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Excel


def _sheet_name(value: str, used: set[str], index: int) -> str:
    cleaned = re.sub(r"[\[\]:*?/\\]", "", value).strip() or f"章節{index}"
    cleaned = cleaned[:28]
    candidate = f"{index:02d}_{cleaned}"
    suffix = 1
    while candidate in used:
        suffix += 1
        candidate = f"{index:02d}_{cleaned[:24]}_{suffix}"
    used.add(candidate)
    return candidate


def render_xlsx(report: StockReport) -> bytes:
    """輸出多工作表 Excel；每章節一張表。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    def argb(value: str) -> str:
        """openpyxl 需要 aRGB；專案色票是 6 位 hex。"""
        cleaned = value.lstrip("#")
        return cleaned if len(cleaned) == 8 else f"FF{cleaned}"

    workbook = Workbook()
    workbook.remove(workbook.active)
    title_font = Font(name="Heiti TC", size=18, bold=True, color=argb(_DARK))
    h1_font = Font(name="Heiti TC", size=14, bold=True, color=argb(_TEAL))
    h2_font = Font(name="Heiti TC", size=10, bold=True, color=argb(_DARK))
    body_font = Font(name="Heiti TC", size=9, color=argb("#334155"))
    faint_font = Font(name="Heiti TC", size=8, color=argb(_MUTED))
    head_fill = PatternFill("solid", fgColor=argb(_DARK))
    surface_fill = PatternFill("solid", fgColor=argb(_SURFACE))
    thin = Side(style="thin", color=argb(_LINE))
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(wrap_text=True, vertical="top")
    right = Alignment(horizontal="right", vertical="top", wrap_text=True)

    def write_row(
        sheet: Any, row: int, values: list[Any], *, font: Any = body_font, fill: Any = None, align: Any = wrap
    ) -> int:
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row, column=column, value=value)
            cell.font = font
            cell.alignment = align
            cell.border = border
            if fill:
                cell.fill = fill
        return row + 1

    used: set[str] = set()
    cover = workbook.create_sheet("封面")
    cover.column_dimensions["A"].width = 20
    cover.column_dimensions["B"].width = 72
    cover["A1"] = report.title
    cover["A1"].font = title_font
    cover.merge_cells("A1:B1")
    cover["A2"] = report.subtitle
    cover["A2"].font = Font(name="Heiti TC", size=11, color=argb(_MUTED))
    cover.merge_cells("A2:B2")
    row = 4
    for key, value in (
        ("生成時間", report.generated_at),
        ("資料截至", report.data_as_of),
        ("結果版本", report.version),
        ("產業 / 市場", f"{report.industry or '—'} / {report.market}"),
        ("文件性質", report.source_note),
    ):
        cover.cell(row=row, column=1, value=key).font = faint_font
        cover.cell(row=row, column=1).fill = surface_fill
        cover.cell(row=row, column=2, value=value).font = body_font
        cover.cell(row=row, column=2).alignment = wrap
        row += 1
    row += 1
    cover.cell(row=row, column=1, value="報告章節").font = h2_font
    row += 1
    for index, item in enumerate(report.sections, start=1):
        cover.cell(row=row, column=1, value=f"{index}.").font = body_font
        cover.cell(row=row, column=2, value=item.title).font = body_font
        row += 1
    row += 1
    cover.cell(row=row, column=1, value="免責聲明").font = h2_font
    row += 1
    cover.cell(row=row, column=1, value=report.disclaimer).font = faint_font
    cover.cell(row=row, column=1).alignment = wrap
    cover.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
    cover.row_dimensions[row].height = 60

    for index, item in enumerate(report.sections, start=1):
        sheet = workbook.create_sheet(_sheet_name(item.title, used, index))
        sheet.sheet_view.showGridLines = False
        sheet.column_dimensions["A"].width = 22
        for column in range(2, 10):
            sheet.column_dimensions[get_column_letter(column)].width = 18
        sheet["A1"] = f"{index}. {item.title}"
        sheet["A1"].font = h1_font
        sheet.merge_cells("A1:I1")
        row = 2
        if item.subtitle:
            sheet.cell(row=row, column=1, value=item.subtitle).font = faint_font
            sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=9)
            row += 1
        for paragraph in item.paragraphs:
            sheet.cell(row=row, column=1, value=paragraph).font = body_font
            sheet.cell(row=row, column=1).alignment = wrap
            sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=9)
            sheet.row_dimensions[row].height = max(24, 14 * (len(paragraph) // 70 + 1))
            row += 1
        if item.metrics:
            row += 1
            row = write_row(
                sheet,
                row,
                ["指標", "數值", "說明"],
                font=Font(name="Heiti TC", size=9, bold=True, color=argb("#FFFFFF")),
                fill=head_fill,
            )
            for metric in item.metrics:
                row = write_row(sheet, row, [metric.label, metric.value, metric.note])
            row += 1
        for bullet in item.bullets:
            sheet.cell(row=row, column=1, value=f"• {bullet}").font = body_font
            sheet.cell(row=row, column=1).alignment = wrap
            sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=9)
            sheet.row_dimensions[row].height = max(20, 14 * (len(bullet) // 70 + 1))
            row += 1
        if item.bullets:
            row += 1
        for table in item.tables:
            sheet.cell(row=row, column=1, value=table.title).font = h2_font
            row += 1
            row = write_row(
                sheet,
                row,
                table.columns,
                font=Font(name="Heiti TC", size=8, bold=True, color=argb("#FFFFFF")),
                fill=head_fill,
            )
            aligns = table.align or ["left"] * len(table.columns)
            for values in table.rows:
                for column, value in enumerate(values, start=1):
                    cell = sheet.cell(row=row, column=column, value=value)
                    cell.font = body_font
                    cell.alignment = right if aligns[column - 1] == "right" else wrap
                    cell.border = border
                row += 1
            if table.note:
                sheet.cell(row=row, column=1, value=f"註：{table.note}").font = faint_font
                sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=9)
                row += 1
            row += 1
        for chart in item.charts:
            sheet.cell(row=row, column=1, value=f"圖表：{chart.title}（請參閱 PDF／Word 版本）").font = faint_font
            sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=9)
            row += 1
        for note in item.notes:
            sheet.cell(row=row, column=1, value=f"註：{note}").font = faint_font
            sheet.cell(row=row, column=1).alignment = wrap
            sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=9)
            row += 1
        sheet.freeze_panes = "A2"

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def render(report: StockReport, fmt: str) -> tuple[bytes, str, str]:
    """依格式輸出，回傳 (內容, media type, 副檔名)。"""
    if fmt not in FORMAT_BY_KEY:
        raise ValueError(f"不支援的格式：{fmt}")
    payloads = {
        "pdf": render_pdf,
        "markdown": render_markdown,
        "xlsx": render_xlsx,
        "docx": render_docx,
    }
    payload = payloads[fmt](report)
    item = FORMAT_BY_KEY[fmt]
    return payload, item["media_type"], item["extension"]
