"""個股研究報告的文件模型與匯出工具。

這個模組只負責「把已整理好的章節內容排版成 PDF／Markdown／Excel／Word／
HTML／PowerPoint」，不讀取任何資料檔。資料組裝在 `src.web.stock_report`，
避免報告格式與資料源耦合。

個股報告的硬性限制：
- 不提供個股層級的風險調整績效、策略報酬或回測曲線。
- 不出現「買進」「賣出」「目標價」等字樣。
- 每個輸出都保留資料截至日、來源與非投資建議聲明。
"""

from __future__ import annotations

import base64
import json
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from io import BytesIO
from typing import Any, Literal
from xml.sax.saxutils import escape

from src.report import fonts, freshness

ReportFormat = Literal["pdf", "markdown", "xlsx", "docx", "html", "pptx", "json"]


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
    schema_version: int = 1
    report_id: str = ""
    snapshot_id: str | None = None
    config_hash: str | None = None
    git_commit: str | None = None
    git_dirty: bool = False
    git_diff_sha256: str | None = None
    input_hashes: dict[str, str] = field(default_factory=dict)
    holdout_policy_sha256: str | None = None
    dataset_as_of: dict[str, str] = field(default_factory=dict)
    expected_as_of: dict[str, str] = field(default_factory=dict)
    stale_datasets: list[str] = field(default_factory=list)
    freshness_as_of: str = ""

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
        "risk",
        "風險特徵（描述性）",
        "市場與量化",
        "近 252 交易日的波動、beta、最大回撤與流動性；營運監控用途，不用於研究驗證。",
        True,
        75,
    ),
    SectionSpec(
        "industry",
        "同業比較",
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
        False,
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
        "長期觀察與量化檢核（非 SWOT）",
        "事件與展望",
        "由可驗證描述統計產生的正向、負向、估值位置與風險觀察；不是質化 SWOT 或預測。",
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
    {
        "key": "html",
        "label": "HTML",
        "extension": "html",
        "media_type": "text/html; charset=utf-8",
    },
    {
        "key": "pptx",
        "label": "PowerPoint",
        "extension": "pptx",
        "media_type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    },
    {
        "key": "json",
        "label": "JSON",
        "extension": "json",
        "media_type": "application/json; charset=utf-8",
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
    suffix = f"_{report.report_id[:8]}" if report.report_id else ""
    return f"{report.stock_id}_{name}_研究報告_{stamp}{suffix}.{extension}"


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
        report.report_id,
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


def _freshness_date(report: StockReport) -> date | None:
    """Freshness reference date; freeze it at generation time for determinism."""
    if report.freshness_as_of:
        try:
            return datetime.strptime(report.freshness_as_of, "%Y-%m-%d").date()
        except ValueError:
            pass
    return None


def freshness_rows(report: StockReport) -> list[list[str]]:
    """資料新鮮度表格列；供 PDF／HTML／Markdown／Word／Excel 共用。"""
    rows: list[list[str]] = []
    for item in freshness.evaluate(
        report.dataset_as_of,
        as_of=_freshness_date(report),
        expected_as_of=report.expected_as_of,
    ):
        rows.append(
            [
                item.label,
                item.as_of or "—",
                item.expected_as_of or "—",
                item.lag_label,
                f"{item.threshold_days} 天",
                "落後" if item.stale else "正常",
            ]
        )
    return rows


def stale_labels(report: StockReport) -> list[str]:
    """回傳已落後門檻的資料集名稱。"""
    return [
        item.label
        for item in freshness.evaluate(
            report.dataset_as_of,
            as_of=_freshness_date(report),
            expected_as_of=report.expected_as_of,
        )
        if item.stale
    ]


def data_version_label(report: StockReport) -> str:
    """Human-readable data/code version for the cover."""
    if report.snapshot_id:
        return report.snapshot_id
    if report.git_dirty:
        return "live（工作區有未提交變更）"
    return "live（非凍結快照）"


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
        f"- 資料截至（最新）：{report.data_as_of}",
        f"- 新鮮度計算日：{report.freshness_as_of or '—'}",
        f"- 結果版本：{report.version}",
        f"- 報告 ID：{report.report_id or '—'}",
        f"- 資料版本：{data_version_label(report)}",
        f"- 文件性質：{report.source_note}",
        "",
    ]
    if report.dataset_as_of:
        lines.extend(
            [
                "## 資料新鮮度",
                "",
                "| 資料集 | 最新 | 預期 | 落後 | 門檻 | 狀態 |",
                "|---|---|---|---:|---:|---|",
            ]
        )
        for row in freshness_rows(report):
            lines.append("| " + " | ".join(_md_cell(value) for value in row) + " |")
        lines.append("")
    if report.stale_datasets:
        lines.extend([f"> **資料落後警示：** {'、'.join(report.stale_datasets)}未達預期日期。", ""])
    lines.extend(
        [
            "## 目錄",
            "",
        ]
    )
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
# HTML


def _html_text(value: Any) -> str:
    """HTML 內文跳脫。"""
    return escape(str(value))


def _html_attr(value: Any) -> str:
    """HTML 屬性跳脫（含雙引號）。"""
    return escape(str(value), {'"': "&quot;"})


_HTML_CSS = """
:root {
  --ink: #0f172a;
  --muted: #64748b;
  --faint: #94a3b8;
  --teal: #0f766e;
  --teal-soft: #ccfbf1;
  --line: #dbe3ec;
  --surface: #f8fafc;
  --paper: #ffffff;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: #e8eef5;
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC",
    "PingFang TC", "Microsoft JhengHei", sans-serif;
  font-size: 14px;
  line-height: 1.75;
}
.toolbar {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 10px 22px;
  color: #e2e8f0;
  background: rgba(15, 23, 42, .96);
  backdrop-filter: blur(8px);
  font-size: 11px;
}
.toolbar strong { color: #5eead4; letter-spacing: .12em; }
.toolbar span { color: #94a3b8; }
.toolbar button {
  border: 1px solid rgba(94, 234, 212, .4);
  border-radius: 999px;
  padding: 6px 14px;
  color: #5eead4;
  background: transparent;
  font: inherit;
  cursor: pointer;
}
.toolbar button:hover { background: rgba(94, 234, 212, .1); }
.page {
  max-width: 1080px;
  margin: 26px auto 60px;
  padding: 46px 56px 52px;
  background: var(--paper);
  border: 1px solid #d7e0ea;
  border-radius: 8px;
  box-shadow: 0 18px 50px rgba(15, 23, 42, .1);
}
.cover { padding-bottom: 26px; border-bottom: 3px solid var(--teal); }
.kicker {
  color: var(--teal);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: .18em;
  text-transform: uppercase;
}
h1 {
  margin: 10px 0 8px;
  font-size: 34px;
  line-height: 1.25;
  letter-spacing: -.02em;
}
.subtitle { margin: 0; color: var(--muted); font-size: 15px; }
.meta {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 10px;
  margin: 22px 0 0;
  padding: 0;
  list-style: none;
}
.meta li {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 7px;
  background: var(--surface);
  font-size: 11px;
  color: var(--muted);
}
.meta strong { display: block; margin-top: 2px; color: var(--ink); font-size: 12px; font-weight: 600; }
.source-line {
  margin: 18px 0 0;
  padding: 12px 14px;
  border-left: 3px solid var(--teal);
  background: #f0fdfa;
  color: #334155;
  font-size: 11px;
}
.freshness {
  margin: 18px 0 0;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface);
}
.freshness h2 { margin: 0 0 8px; font-size: 12px; letter-spacing: .08em; color: var(--teal); }
.freshness table { font-size: 11px; }
.freshness tr.stale td { color: #b91c1c; background: #fef2f2; }
.freshness-warning {
  margin: 12px 0 0;
  padding: 10px 12px;
  border: 1px solid #fecaca;
  border-radius: 7px;
  background: #fef2f2;
  color: #991b1b;
  font-size: 11px;
}
.toc {
  margin: 30px 0;
  padding: 20px 24px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface);
}
.toc h2 { margin: 0 0 10px; font-size: 13px; letter-spacing: .12em; color: var(--teal); }
.toc ol { columns: 2; column-gap: 34px; margin: 0; padding-left: 18px; }
.toc li { margin: 3px 0; font-size: 12px; break-inside: avoid; }
.toc a { color: #334155; text-decoration: none; }
.toc a:hover { color: var(--teal); text-decoration: underline; }
.section { margin: 0 0 34px; padding-top: 6px; }
.section-head {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  margin: 0 0 14px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--line);
}
.section-number {
  flex: 0 0 auto;
  min-width: 34px;
  padding: 3px 7px;
  border-radius: 5px;
  color: var(--teal);
  background: var(--teal-soft);
  font-size: 11px;
  font-weight: 700;
  text-align: center;
}
.section h2 { margin: 0; font-size: 21px; line-height: 1.35; }
.section-subtitle { margin: 3px 0 0; color: var(--muted); font-size: 12px; }
.section p { margin: 8px 0; }
.metric-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 10px;
  margin: 14px 0 18px;
}
.metric {
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: linear-gradient(180deg, #ffffff, var(--surface));
}
.metric span { display: block; color: var(--muted); font-size: 10px; letter-spacing: .04em; }
.metric strong { display: block; margin: 3px 0; font-size: 19px; line-height: 1.3; }
.metric small { color: var(--faint); font-size: 10px; }
.bullets { margin: 10px 0 14px; padding-left: 20px; }
.bullets li { margin: 4px 0; }
.table-block { margin: 16px 0 18px; }
.table-block h3 { margin: 0 0 7px; font-size: 13px; color: #334155; }
.table-wrap { overflow-x: auto; border: 1px solid var(--line); border-radius: 7px; }
table { width: 100%; border-collapse: collapse; font-size: 11px; }
th, td { padding: 7px 9px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }
th { color: #f8fafc; background: #0f172a; font-weight: 600; white-space: nowrap; }
tbody tr:nth-child(even) { background: #f8fafc; }
tbody tr:last-child td { border-bottom: 0; }
th.right, td.right { text-align: right; }
.note {
  margin: 6px 0 0;
  padding-left: 10px;
  border-left: 2px solid var(--line);
  color: var(--muted);
  font-size: 10px;
  line-height: 1.6;
}
figure.chart {
  margin: 18px 0;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface);
}
figure.chart img { display: block; width: 100%; height: auto; border-radius: 4px; background: #fff; }
figure.chart figcaption { margin-top: 8px; color: var(--muted); font-size: 10px; text-align: center; }
.report-footer {
  margin-top: 36px;
  padding-top: 22px;
  border-top: 3px solid var(--teal);
}
.report-footer h2 { margin: 0 0 8px; font-size: 18px; }
.report-footer p { margin: 6px 0; font-size: 11px; color: #334155; }
.disclaimer {
  margin-top: 14px !important;
  padding: 13px 15px;
  border: 1px solid #fde68a;
  border-radius: 7px;
  background: #fffbeb;
  color: #78350f !important;
  font-size: 10px !important;
  line-height: 1.7;
}
@media (max-width: 760px) {
  .page { margin: 0; padding: 28px 20px; border-radius: 0; border-left: 0; border-right: 0; }
  .toc ol { columns: 1; }
  h1 { font-size: 27px; }
  .toolbar span { display: none; }
}
@media print {
  @page { size: A4; margin: 14mm; }
  body { background: #fff; font-size: 10.5pt; }
  .toolbar { display: none; }
  .page { max-width: none; margin: 0; padding: 0; border: 0; box-shadow: none; }
  .section { break-inside: auto; }
  .section-head, .metric-grid, .table-block, figure.chart, .toc { break-inside: avoid; }
  h1, h2, h3 { break-after: avoid; }
  a { color: inherit; text-decoration: none; }
}
"""


def render_html(report: StockReport) -> bytes:
    """輸出 standalone HTML；圖表以 base64 內嵌，可離線預覽與列印。"""
    parts: list[str] = [
        "<!doctype html>",
        '<html lang="zh-Hant">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{_html_text(report.title)}</title>",
        "<style>",
        _HTML_CSS,
        "</style>",
        "</head>",
        "<body>",
        '<div class="toolbar">',
        "<strong>HTML 預覽</strong>",
        f"<span>{_html_text(report.generated_at)} · 最新資料 {_html_text(report.data_as_of)}</span>",
        '<button type="button" onclick="window.print()">列印／另存 PDF</button>',
        "</div>",
        '<main class="page">',
        '<header class="cover">',
        '<div class="kicker">EQUITY RESEARCH · DESCRIPTIVE REPORT</div>',
        f"<h1>{_html_text(report.title)}</h1>",
        f'<p class="subtitle">{_html_text(report.subtitle)}</p>',
        '<ul class="meta">',
        f"<li>生成時間<strong>{_html_text(report.generated_at)}</strong></li>",
        f"<li>資料截至（最新）<strong>{_html_text(report.data_as_of)}</strong></li>",
        f"<li>結果版本<strong>{_html_text(report.version)}</strong></li>",
        f"<li>市場／群組<strong>{_html_text(report.market)} · {_html_text(report.group)}</strong></li>",
        f"<li>報告 ID<strong>{_html_text((report.report_id[:12] + '…') if report.report_id else '—')}</strong></li>",
        f"<li>資料版本<strong>{_html_text(data_version_label(report))}</strong></li>",
        "</ul>",
        f'<p class="source-line">{_html_text(report.source_note)}</p>',
    ]
    if report.dataset_as_of:
        parts.extend(
            [
                '<div class="freshness">',
                "<h2>資料新鮮度</h2>",
                "<table><thead><tr><th>資料集</th><th>最新</th><th>預期</th><th class=\"right\">落後</th>"
                "<th class=\"right\">門檻</th><th>狀態</th></tr></thead><tbody>",
            ]
        )
        for row in freshness_rows(report):
            css = ' class="stale"' if row[-1] == "落後" else ""
            parts.append(
                f"<tr{css}>"
                + "".join(f"<td>{_html_text(value)}</td>" for value in row)
                + "</tr>"
            )
        parts.extend(["</tbody></table>", "</div>"])
    if report.stale_datasets:
        parts.append(
            f'<p class="freshness-warning">資料落後警示：{_html_text("、".join(report.stale_datasets))}'
            "未達預期日期；相關指標不代表最新狀況。</p>"
        )
    parts.extend(
        [
            "</header>",
            '<nav class="toc">',
            "<h2>目錄</h2>",
            "<ol>",
        ]
    )
    for index, section in enumerate(report.sections, start=1):
        parts.append(f'<li><a href="#section-{index}">{_html_text(section.title)}</a></li>')
    parts.extend(["</ol>", "</nav>"])

    for index, section in enumerate(report.sections, start=1):
        parts.extend(
            [
                f'<section class="section" id="section-{index}">',
                '<div class="section-head">',
                f'<span class="section-number">{index:02d}</span>',
                "<div>",
                f"<h2>{_html_text(section.title)}</h2>",
            ]
        )
        if section.subtitle:
            parts.append(f'<p class="section-subtitle">{_html_text(section.subtitle)}</p>')
        parts.extend(["</div>", "</div>"])
        for paragraph in section.paragraphs:
            parts.append(f"<p>{_html_text(paragraph)}</p>")
        if section.metrics:
            parts.append('<div class="metric-grid">')
            for metric in section.metrics:
                note = f"<small>{_html_text(metric.note)}</small>" if metric.note else ""
                parts.append(
                    '<div class="metric">'
                    f"<span>{_html_text(metric.label)}</span>"
                    f"<strong>{_html_text(metric.value)}</strong>"
                    f"{note}</div>"
                )
            parts.append("</div>")
        if section.bullets:
            parts.append('<ul class="bullets">')
            parts.extend(f"<li>{_html_text(bullet)}</li>" for bullet in section.bullets)
            parts.append("</ul>")
        for table in section.tables:
            aligns = table.align or ["left"] * len(table.columns)
            parts.extend(
                [
                    '<div class="table-block">',
                    f"<h3>{_html_text(table.title)}</h3>",
                    '<div class="table-wrap"><table>',
                    "<thead><tr>",
                ]
            )
            for column, align in zip(table.columns, aligns, strict=False):
                css = ' class="right"' if align == "right" else ""
                parts.append(f"<th{css}>{_html_text(column)}</th>")
            parts.extend(["</tr></thead>", "<tbody>"])
            for row in table.rows:
                parts.append("<tr>")
                for value, align in zip(row, aligns, strict=False):
                    css = ' class="right"' if align == "right" else ""
                    parts.append(f"<td{css}>{_html_text(value)}</td>")
                parts.append("</tr>")
            parts.extend(["</tbody>", "</table></div>"])
            if table.note:
                parts.append(f'<p class="note">註：{_html_text(table.note)}</p>')
            parts.append("</div>")
        for chart in section.charts:
            encoded = base64.b64encode(chart.png).decode("ascii")
            caption = chart.caption or chart.title
            parts.extend(
                [
                    '<figure class="chart">',
                    f'<img src="data:image/png;base64,{encoded}" alt="{_html_attr(caption)}">',
                    f"<figcaption>{_html_text(caption)}</figcaption>",
                    "</figure>",
                ]
            )
        for note in section.notes:
            parts.append(f'<p class="note">註：{_html_text(note)}</p>')
        parts.append("</section>")

    parts.extend(
        [
            '<footer class="report-footer">',
            "<h2>資料來源與聲明</h2>",
            f"<p>{_html_text(report.source_note)}</p>",
            f'<p class="disclaimer">{_html_text(report.disclaimer)}</p>',
            "</footer>",
            "</main>",
            "</body>",
            "</html>",
        ]
    )
    return "\n".join(parts).encode("utf-8")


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
    """Register the vendored TrueType font so CJK glyphs are embedded."""
    return fonts.register_pdf_font()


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
            keepWithNext=True,
        ),
        "h2": ParagraphStyle(
            "h2",
            fontName=font,
            fontSize=10.5,
            leading=15,
            textColor=_rgb(_DARK),
            spaceBefore=9,
            spaceAfter=4,
            keepWithNext=True,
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
    """輸出 A4 PDF；使用 vendored Noto Sans TC TrueType 字型（嵌入子集）。"""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        CondPageBreak,
        Image,
        KeepTogether,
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
    content_width = page_width - 36 * mm
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title=report.title,
        author="量化智研 Quant Intelligence 研究控制台",
        subject=f"{report.stock_id} {report.name} 個股研究報告",
        creator="量化智研 Quant Intelligence",
    )
    story: list[Any] = []
    story.append(Spacer(1, 27 * mm))
    story.append(Paragraph("QUANT INTELLIGENCE · 個股研究報告", styles["cover_kicker"]))
    story.append(Paragraph(escape(report.title), styles["cover_title"]))
    story.append(Paragraph(escape(report.subtitle), styles["cover_subtitle"]))
    story.append(Spacer(1, 12 * mm))
    meta_rows = [
        ["生成時間", report.generated_at],
        ["資料截至（最新）", report.data_as_of],
        ["結果版本", report.version],
        ["報告 ID", (report.report_id[:12] + "…") if report.report_id else "—"],
        ["資料版本", data_version_label(report)],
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
    story.append(Spacer(1, 6 * mm))
    if report.dataset_as_of:
        story.append(Paragraph("資料新鮮度", styles["h2"]))
        freshness_table = ReportTable(
            "資料新鮮度",
            ["資料集", "最新", "預期", "落後", "門檻", "狀態"],
            freshness_rows(report),
            align=["left", "left", "left", "right", "right", "left"],
        )
        story.append(_pdf_data_table(freshness_table, styles, content_width))
        if report.stale_datasets:
            story.append(
                Paragraph(
                    "資料落後警示：" + "、".join(report.stale_datasets) + "未達預期日期；相關指標不代表最新狀況。",
                    styles["small"],
                )
            )
        story.append(Spacer(1, 4 * mm))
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

    for index, section in enumerate(report.sections, start=1):
        story.append(CondPageBreak(55 * mm))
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
            block: list[Any] = [
                Paragraph(escape(table.title), styles["h2"]),
                _pdf_data_table(table, styles, content_width),
            ]
            if table.note:
                block.append(Paragraph(f"註：{escape(table.note)}", styles["small"]))
            story.append(KeepTogether(block))
            story.append(Spacer(1, 2 * mm))
        for chart in section.charts:
            image_width = content_width
            image_height = image_width * max(0.18, min(chart.aspect, 0.8))
            block = [
                Paragraph(escape(chart.title), styles["h2"]),
                Image(BytesIO(chart.png), width=image_width, height=image_height),
            ]
            if chart.caption:
                block.append(Paragraph(escape(chart.caption), styles["small"]))
            story.append(KeepTogether(block))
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
        canvas.drawString(18 * mm, page_height - 12 * mm, report.title)
        canvas.drawRightString(page_width - 18 * mm, 11 * mm, f"第 {document.page} 頁")
        canvas.drawString(18 * mm, 11 * mm, f"最新資料 {report.data_as_of} · 研究用途")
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
    normal.font.name = "Noto Sans TC"
    normal.font.size = Pt(9.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Noto Sans TC")
    normal.paragraph_format.line_spacing = 1.35
    normal.paragraph_format.space_after = Pt(4)

    for name, size, color in (
        ("Title", 24, _DARK),
        ("Heading 1", 15, _TEAL),
        ("Heading 2", 11, _DARK),
    ):
        style = document.styles[name]
        style.font.name = "Noto Sans TC"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor(*[int(color[index : index + 2], 16) for index in (1, 3, 5)])
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Noto Sans TC")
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
        ("資料截至（最新）", report.data_as_of),
        ("結果版本", report.version),
        ("報告 ID", (report.report_id[:12] + "…") if report.report_id else "—"),
        ("資料版本", data_version_label(report)),
        ("產業 / 市場", f"{report.industry or '—'} / {report.market}"),
        ("文件性質", report.source_note),
    ):
        cells = meta.add_row().cells
        _docx_set_cell_text(cells[0], key, bold=True, size=8)
        _docx_set_cell_text(cells[1], value, size=8)
        _docx_set_cell_shading(cells[0], _SURFACE)

    document.add_paragraph()
    if report.dataset_as_of:
        document.add_heading("資料新鮮度", level=2)
        fresh_table = document.add_table(rows=1, cols=6)
        fresh_table.style = "Table Grid"
        for index, column in enumerate(["資料集", "最新", "預期", "落後", "門檻", "狀態"]):
            _docx_set_cell_text(fresh_table.rows[0].cells[index], column, bold=True, color="#FFFFFF", size=7)
            _docx_set_cell_shading(fresh_table.rows[0].cells[index], _DARK)
        for row in freshness_rows(report):
            cells = fresh_table.add_row().cells
            for index, value in enumerate(row):
                _docx_set_cell_text(cells[index], value, size=7)
        if report.stale_datasets:
            warning = document.add_paragraph(
                "資料落後警示：" + "、".join(report.stale_datasets) + "未達預期日期；相關指標不代表最新狀況。"
            )
            warning.runs[0].font.size = Pt(7)
            warning.runs[0].font.color.rgb = RGBColor(185, 28, 28)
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
    footer_run = footer_paragraph.add_run(
        f"量化智研 Quant Intelligence 研究控制台 · 最新資料 {report.data_as_of} · 第 "
    )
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


# ---------------------------------------------------------------------------
# PowerPoint


def render_pptx(report: StockReport) -> bytes:
    """輸出 16:9 PowerPoint；長章節、大表與圖表會自動分頁。"""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    ink = RGBColor.from_string(_DARK.lstrip("#"))
    teal = RGBColor.from_string(_TEAL.lstrip("#"))
    muted = RGBColor.from_string(_MUTED.lstrip("#"))
    surface = RGBColor.from_string(_SURFACE.lstrip("#"))
    white = RGBColor(0xFF, 0xFF, 0xFF)
    pale = RGBColor(0xCB, 0xD5, 0xE1)
    faint = RGBColor(0x94, 0xA3, 0xB8)

    slide_width = 13.333
    left = 0.62
    content_width = 12.09
    top_limit = 1.30
    bottom_limit = 7.02

    state: dict[str, Any] = {"slide": None, "cursor": top_limit, "title": "", "subtitle": ""}

    def paint(slide: Any, color: RGBColor) -> None:
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = color

    def style_run(run: Any, size: float, color: RGBColor, *, bold: bool = False) -> None:
        run.font.name = "Noto Sans TC"
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color

    def add_text(
        slide: Any,
        x: float,
        y: float,
        width: float,
        height: float,
        value: str,
        size: float,
        color: RGBColor,
        *,
        bold: bool = False,
        align: Any = PP_ALIGN.LEFT,
        spacing: float = 1.08,
    ) -> Any:
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(width), Inches(height))
        frame = box.text_frame
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = Inches(0.02)
        frame.margin_top = frame.margin_bottom = Inches(0.01)
        paragraph = frame.paragraphs[0]
        paragraph.text = value
        paragraph.alignment = align
        paragraph.line_spacing = spacing
        for run in paragraph.runs:
            style_run(run, size, color, bold=bold)
        return box

    def add_top_bar(slide: Any) -> None:
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(0.09))
        bar.fill.solid()
        bar.fill.fore_color.rgb = teal
        bar.line.fill.background()

    def add_footer(slide: Any) -> None:
        add_text(
            slide,
            left,
            7.14,
            content_width,
            0.22,
            f"{report.stock_id} {report.name} · 最新資料 {report.data_as_of} · 非投資建議",
            7.5,
            faint,
        )

    def new_slide(title: str, subtitle: str, *, continued: bool = False) -> None:
        slide = prs.slides.add_slide(blank)
        paint(slide, white)
        add_top_bar(slide)
        add_footer(slide)
        display = f"{title}（續）" if continued else title
        if display:
            size = 19 if len(display) <= 30 else 16
            add_text(slide, left, 0.34, content_width, 0.50, display, size, ink, bold=True)
        if subtitle and not continued:
            add_text(slide, left, 0.83, content_width, 0.30, subtitle, 9, muted)
            cursor = 1.30
        else:
            cursor = 1.22
        state["slide"] = slide
        state["cursor"] = cursor

    def new_continuation() -> None:
        new_slide(str(state["title"]), str(state["subtitle"]), continued=True)

    def ensure_space(height: float) -> None:
        if float(state["cursor"]) + height > bottom_limit:
            new_continuation()

    def split_text(value: str, limit: int) -> list[str]:
        value = str(value).strip()
        if not value:
            return []
        if len(value) <= limit:
            return [value]
        chunks: list[str] = []
        start = 0
        while start < len(value):
            end = min(len(value), start + limit)
            if end < len(value):
                window = value[start:end]
                for punct in ("。", "！", "？", "；", "\n"):
                    position = window.rfind(punct)
                    if position >= int(limit * 0.55):
                        end = start + position + 1
                        break
            if end <= start:
                end = min(len(value), start + limit)
            chunk = value[start:end].strip()
            if chunk:
                chunks.append(chunk)
            start = end
        return chunks

    def add_paragraphs(
        paragraphs: list[str],
        *,
        size: float = 11.0,
        color: RGBColor | None = None,
        prefix: str = "",
    ) -> None:
        text_color = color or ink
        for paragraph in paragraphs:
            for chunk in split_text(prefix + str(paragraph), 470 if size >= 10 else 620):
                height = max(0.32, (size / 50.0) * math.ceil(len(chunk) / 58.0) + 0.08)
                ensure_space(height)
                add_text(
                    state["slide"],
                    left,
                    float(state["cursor"]),
                    content_width,
                    height,
                    chunk,
                    size,
                    text_color,
                    spacing=1.12,
                )
                state["cursor"] = float(state["cursor"]) + height + 0.05

    def add_bullets(bullets: list[str]) -> None:
        group: list[str] = []
        group_height = 0.10

        def flush() -> None:
            nonlocal group, group_height
            if not group:
                return
            ensure_space(group_height)
            box = state["slide"].shapes.add_textbox(
                Inches(left), Inches(float(state["cursor"])), Inches(content_width), Inches(group_height)
            )
            frame = box.text_frame
            frame.word_wrap = True
            frame.margin_left = frame.margin_right = Inches(0.02)
            frame.margin_top = frame.margin_bottom = Inches(0.01)
            for index, bullet in enumerate(group):
                paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
                paragraph.text = f"• {bullet}"
                paragraph.space_after = Pt(4)
                paragraph.line_spacing = 1.08
                for run in paragraph.runs:
                    style_run(run, 10.5, ink)
            state["cursor"] = float(state["cursor"]) + group_height + 0.08
            group = []
            group_height = 0.10

        for bullet in bullets:
            height = max(0.24, 0.235 * math.ceil(len(bullet) / 54.0))
            if group and float(state["cursor"]) + group_height + height > bottom_limit:
                flush()
            group.append(bullet)
            group_height += height
        flush()

    def add_table(
        rows: list[list[str]],
        widths: list[float],
        *,
        font_size: float = 8.0,
        row_height: float = 0.28,
    ) -> None:
        if not rows:
            return
        header = rows[0]
        pending = list(rows[1:])
        while True:
            available = bottom_limit - float(state["cursor"])
            needed = row_height * (2 if pending else 1)
            if available < needed:
                new_continuation()
                continue
            max_rows = max(1, int((available - row_height) / row_height))
            chunk = pending[:max_rows]
            pending = pending[max_rows:]
            block = [header, *chunk] if chunk or not pending else [header]
            if not block:
                break
            table_height = row_height * len(block)
            shape = state["slide"].shapes.add_table(
                len(block),
                len(widths),
                Inches(left),
                Inches(float(state["cursor"])),
                Inches(sum(widths)),
                Inches(table_height),
            )
            table = shape.table
            for index, width in enumerate(widths):
                table.columns[index].width = Inches(width)
            for row_index, values in enumerate(block):
                table.rows[row_index].height = Inches(row_height)
                for column_index in range(len(widths)):
                    cell = table.cell(row_index, column_index)
                    cell.text = str(values[column_index]) if column_index < len(values) else ""
                    cell.margin_left = cell.margin_right = Inches(0.04)
                    cell.margin_top = cell.margin_bottom = Inches(0.02)
                    cell.vertical_anchor = MSO_ANCHOR.TOP
                    cell.fill.solid()
                    if row_index == 0:
                        cell.fill.fore_color.rgb = ink
                    elif row_index % 2 == 0:
                        cell.fill.fore_color.rgb = surface
                    else:
                        cell.fill.fore_color.rgb = white
                    for paragraph in cell.text_frame.paragraphs:
                        paragraph.line_spacing = 1.0
                        for run in paragraph.runs:
                            style_run(
                                run,
                                font_size,
                                white if row_index == 0 else ink,
                                bold=row_index == 0,
                            )
            state["cursor"] = float(state["cursor"]) + table_height + 0.12
            if not pending:
                break
            new_continuation()

    def add_chart(chart: Chart) -> None:
        width = 8.4
        height = width * chart.aspect
        if float(state["cursor"]) + height + 0.4 > bottom_limit:
            new_continuation()
        available = bottom_limit - float(state["cursor"]) - 0.32
        if height > available:
            width = max(3.2, available / max(chart.aspect, 0.12))
            height = width * chart.aspect
        chart_left = (slide_width - width) / 2.0
        state["slide"].shapes.add_picture(
            BytesIO(chart.png),
            Inches(chart_left),
            Inches(float(state["cursor"])),
            width=Inches(width),
        )
        state["cursor"] = float(state["cursor"]) + height + 0.08
        add_text(
            state["slide"],
            left,
            float(state["cursor"]),
            content_width,
            0.26,
            chart.caption or chart.title,
            8,
            muted,
            align=PP_ALIGN.CENTER,
        )
        state["cursor"] = float(state["cursor"]) + 0.28

    # 封面
    cover = prs.slides.add_slide(blank)
    paint(cover, ink)
    accent = cover.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.16), prs.slide_height)
    accent.fill.solid()
    accent.fill.fore_color.rgb = teal
    accent.line.fill.background()
    add_text(cover, 1.0, 1.05, 11.2, 0.35, "EQUITY RESEARCH · DESCRIPTIVE REPORT", 10, teal, bold=True)
    add_text(cover, 1.0, 1.55, 11.2, 1.7, report.title, 34, white, bold=True, spacing=1.1)
    add_text(cover, 1.0, 3.35, 11.2, 0.45, report.subtitle, 16, pale)
    add_text(
        cover,
        1.0,
        4.15,
        11.2,
        0.30,
        f"生成時間 {report.generated_at} · 最新資料 {report.data_as_of} · 版本 {report.version}",
        10,
        faint,
    )
    underline = cover.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(1.0), Inches(4.70), Inches(4.2), Inches(0.02))
    underline.fill.solid()
    underline.fill.fore_color.rgb = teal
    underline.line.fill.background()
    add_text(cover, 1.0, 5.0, 11.0, 0.8, report.source_note, 9, pale, spacing=1.15)
    add_text(cover, 1.0, 6.35, 11.0, 0.6, report.disclaimer, 7.5, faint, spacing=1.15)

    # 目錄
    toc = prs.slides.add_slide(blank)
    paint(toc, white)
    add_top_bar(toc)
    add_footer(toc)
    add_text(toc, left, 0.38, content_width, 0.5, "目錄", 24, ink, bold=True)
    half = math.ceil(len(report.sections) / 2)
    for column, chunk in enumerate((report.sections[:half], report.sections[half:])):
        box = toc.shapes.add_textbox(
            Inches(left + column * 6.1),
            Inches(1.35),
            Inches(5.75),
            Inches(5.35),
        )
        frame = box.text_frame
        frame.word_wrap = True
        for index, section in enumerate(chunk):
            number = index + 1 if column == 0 else half + index + 1
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = f"{number:02d}   {section.title}"
            paragraph.space_after = Pt(7)
            paragraph.line_spacing = 1.05
            for run in paragraph.runs:
                style_run(run, 11, ink)

    # 章節
    for index, section in enumerate(report.sections, start=1):
        state["title"] = f"{index}. {section.title}"
        state["subtitle"] = section.subtitle
        new_slide(str(state["title"]), section.subtitle)
        add_paragraphs(section.paragraphs)
        if section.metrics:
            add_table(
                [["指標", "數值", "說明"], *[[item.label, item.value, item.note] for item in section.metrics]],
                [2.35, 2.15, 7.59],
                font_size=8.5,
                row_height=0.34,
            )
        add_bullets(section.bullets)
        for table in section.tables:
            width = content_width / max(len(table.columns), 1)
            add_table(
                [table.columns, *table.rows],
                [width] * len(table.columns),
                font_size=7.8,
                row_height=0.28,
            )
            if table.note:
                add_paragraphs([table.note], size=8.5, color=muted, prefix="註：")
        for chart in section.charts:
            add_chart(chart)
        add_paragraphs(section.notes, size=8.5, color=muted, prefix="註：")

    # 結尾
    state["title"] = "資料來源與聲明"
    state["subtitle"] = ""
    new_slide("資料來源與聲明", "")
    add_paragraphs([report.source_note], size=10.5)
    add_paragraphs([report.disclaimer], size=9, color=muted)

    buffer = BytesIO()
    prs.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Excel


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
    title_font = Font(name="Noto Sans TC", size=18, bold=True, color=argb(_DARK))
    h1_font = Font(name="Noto Sans TC", size=14, bold=True, color=argb(_TEAL))
    h2_font = Font(name="Noto Sans TC", size=10, bold=True, color=argb(_DARK))
    body_font = Font(name="Noto Sans TC", size=9, color=argb("#334155"))
    faint_font = Font(name="Noto Sans TC", size=8, color=argb(_MUTED))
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
    for column in ("C", "D", "E", "F"):
        cover.column_dimensions[column].width = 12
    cover["A1"] = report.title
    cover["A1"].font = title_font
    cover.merge_cells("A1:B1")
    cover["A2"] = report.subtitle
    cover["A2"].font = Font(name="Noto Sans TC", size=11, color=argb(_MUTED))
    cover.merge_cells("A2:B2")
    row = 4
    for key, value in (
        ("生成時間", report.generated_at),
        ("資料截至（最新）", report.data_as_of),
        ("結果版本", report.version),
        ("報告 ID", (report.report_id[:12] + "…") if report.report_id else "—"),
        ("資料版本", data_version_label(report)),
        ("產業 / 市場", f"{report.industry or '—'} / {report.market}"),
        ("文件性質", report.source_note),
    ):
        cover.cell(row=row, column=1, value=key).font = faint_font
        cover.cell(row=row, column=1).fill = surface_fill
        cover.cell(row=row, column=2, value=value).font = body_font
        cover.cell(row=row, column=2).alignment = wrap
        row += 1
    row += 1
    if report.dataset_as_of:
        cover.cell(row=row, column=1, value="資料新鮮度").font = h2_font
        row += 1
        for index, value in enumerate(("資料集", "最新", "預期", "落後", "門檻", "狀態"), start=1):
            cell = cover.cell(row=row, column=index, value=value)
            cell.font = faint_font
            cell.fill = surface_fill
        row += 1
        for fresh in freshness_rows(report):
            for index, value in enumerate(fresh, start=1):
                cell = cover.cell(row=row, column=index, value=value)
                cell.font = body_font
                if fresh[-1] == "落後":
                    cell.fill = PatternFill("solid", fgColor="FEE2E2")
            row += 1
        if report.stale_datasets:
            cover.cell(
                row=row,
                column=1,
                value="資料落後警示：" + "、".join(report.stale_datasets) + "未達預期日期。",
            ).font = faint_font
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
                font=Font(name="Noto Sans TC", size=9, bold=True, color=argb("#FFFFFF")),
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
                font=Font(name="Noto Sans TC", size=8, bold=True, color=argb("#FFFFFF")),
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


def render_json(report: StockReport) -> bytes:
    """輸出結構化 JSON；保留所有章節內容，圖表只給中介資料。"""
    payload = {
        "schema_version": report.schema_version,
        "report_id": report.report_id or None,
        "snapshot_id": report.snapshot_id,
        "config_hash": report.config_hash,
        "git_commit": report.git_commit,
        "git_dirty": report.git_dirty,
        "git_diff_sha256": report.git_diff_sha256,
        "input_hashes": report.input_hashes,
        "holdout_policy_sha256": report.holdout_policy_sha256,
        "generated_at": report.generated_at,
        "data_as_of": report.data_as_of,
        "dataset_as_of": report.dataset_as_of,
        "expected_as_of": report.expected_as_of,
        "freshness_as_of": report.freshness_as_of,
        "stale_datasets": report.stale_datasets,
        "freshness": [
            {
                "key": item.key,
                "label": item.label,
                "as_of": item.as_of,
                "expected_as_of": item.expected_as_of,
                "lag_days": item.lag_days,
                "lag_label": item.lag_label,
                "threshold_days": item.threshold_days,
                "stale": item.stale,
                "status_note": item.status_note,
            }
            for item in freshness.evaluate(
                report.dataset_as_of,
                as_of=_freshness_date(report),
                expected_as_of=report.expected_as_of,
            )
        ],
        "version": report.version,
        "stock": {
            "stock_id": report.stock_id,
            "name": report.name,
            "industry": report.industry,
            "market": report.market,
            "group": report.group,
        },
        "title": report.title,
        "subtitle": report.subtitle,
        "source_note": report.source_note,
        "disclaimer": report.disclaimer,
        "chart_policy": "圖表只列中介資料；PNG 請匯出 PDF／Word／HTML／PowerPoint。",
        "sections": [
            {
                "index": index,
                "id": section.id,
                "title": section.title,
                "subtitle": section.subtitle,
                "paragraphs": list(section.paragraphs),
                "metrics": [
                    {"label": metric.label, "value": metric.value, "note": metric.note}
                    for metric in section.metrics
                ],
                "bullets": list(section.bullets),
                "tables": [
                    {
                        "title": table.title,
                        "columns": list(table.columns),
                        "rows": [list(row) for row in table.rows],
                        "note": table.note,
                        "align": list(table.align or ["left"] * len(table.columns)),
                    }
                    for table in section.tables
                ],
                "charts": [
                    {
                        "title": chart.title,
                        "caption": chart.caption,
                        "aspect_ratio": round(chart.aspect, 4),
                        "png_bytes": len(chart.png),
                    }
                    for chart in section.charts
                ],
                "notes": list(section.notes),
            }
            for index, section in enumerate(report.sections, start=1)
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def render(report: StockReport, fmt: str) -> tuple[bytes, str, str]:
    """依格式輸出，回傳 (內容, media type, 副檔名)。"""
    if fmt not in FORMAT_BY_KEY:
        raise ValueError(f"不支援的格式：{fmt}")
    payloads = {
        "pdf": render_pdf,
        "markdown": render_markdown,
        "xlsx": render_xlsx,
        "docx": render_docx,
        "html": render_html,
        "pptx": render_pptx,
        "json": render_json,
    }
    payload = payloads[fmt](report)
    item = FORMAT_BY_KEY[fmt]
    return payload, item["media_type"], item["extension"]
