"""個股研究報告的資料組裝與 API。

報告只讀取本機 `data/clean/`、`data/clean_full/`、`data/holdout/clean_full/`
與已凍結結果的衍生表；不寫入任何資料。2025–2026 只在描述性章節顯示，
不進入研究特徵、風險模型或 holdout 驗證。
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from io import BytesIO
from typing import Any, Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from src.config import PROJECT_ROOT
from src.report import freshness, provenance
from src.report import stock_report as report_model
from src.report.diff import diff_reports
from src.report.diff import render_markdown as render_diff_markdown
from src.report.index_weight import stock_index_weight
from src.report.stock_report import (
    Chart,
    Metric,
    ReportSection,
    ReportTable,
    StockReport,
)
from src.strategies.library import grade_sharpe, strategy_regime_table, strategy_specs
from src.web import stocks

logger = logging.getLogger(__name__)
router = APIRouter()

_REPORT_TITLE = "個股研究報告"
_MAX_TITLE = 120
_REVENUE_MONTHS = 36


class ReportRequest(BaseModel):
    """報告產生請求。"""

    sections: list[str] = Field(default_factory=list)
    format: Literal["pdf", "markdown", "xlsx", "docx", "html", "pptx", "json"] = "pdf"
    title: str | None = Field(default=None, max_length=_MAX_TITLE)


class ReportPreviewRequest(BaseModel):
    """HTML 預覽請求；不產生下載檔案。"""

    sections: list[str] = Field(default_factory=list)
    title: str | None = Field(default=None, max_length=_MAX_TITLE)


@dataclass
class _Bundle:
    """一次報告產生共用的資料快照。"""

    data: dict[str, Any]
    cfg: Any
    code: str
    version: str
    profile: dict[str, Any]
    context: dict[str, Any] | None
    prices: pd.DataFrame
    revenue: pd.DataFrame
    flows: pd.DataFrame
    valuation: pd.DataFrame
    financial: dict[str, Any] | None
    fundamentals: dict[str, Any] | None
    selected: set[str]
    include_charts: bool
    peer_stats: dict[str, Any] | None = None


@router.get("/api/stocks/report/options")
def report_options() -> dict[str, Any]:
    """報告產生器可選章節、格式與預設組合。"""
    return {
        "sections": report_model.section_catalog(),
        "formats": list(report_model.FORMATS),
        "defaults": report_model.DEFAULT_SECTION_IDS,
        "presets": report_model.presets(),
        "max_title": _MAX_TITLE,
        "note": ("報告只使用本機已授權資料；2025–2026 為最終 holdout，僅作描述性顯示。免責聲明固定附上。"),
    }


@router.get("/api/stocks/reports/bundles")
def report_bundles() -> dict[str, Any]:
    """List frozen stock-report bundles under reports/stock/."""
    items: list[dict[str, Any]] = []
    root = PROJECT_ROOT / "reports" / "stock"
    if root.is_dir():
        for path in sorted(root.iterdir()):
            run_path = path / "report_run.json"
            report_path = path / "report.json"
            if not path.is_dir() or not run_path.is_file() or not report_path.is_file():
                continue
            try:
                run = json.loads(run_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            items.append(
                {
                    "id": path.name,
                    "stock_id": run.get("stock_id"),
                    "name": run.get("name"),
                    "version": run.get("version"),
                    "generated_at": run.get("generated_at"),
                    "data_as_of": run.get("data_as_of"),
                    "report_id": run.get("report_id"),
                    "git_dirty": run.get("git_dirty"),
                }
            )
    return {"items": items}


def _bundle_report(bundle_id: str) -> dict[str, Any]:
    """Load one frozen report.json; reject path traversal and unknown bundles."""
    name = str(bundle_id or "").strip()
    if not name or "/" in name or "\\" in name or name in {".", ".."}:
        raise HTTPException(status_code=400, detail="bundle 名稱不合法")
    root = (PROJECT_ROOT / "reports" / "stock").resolve()
    path = (root / name / "report.json").resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="找不到報告 bundle")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="報告 bundle JSON 無法解析") from exc


@router.get("/api/stocks/reports/diff")
def report_diff(old: str, new: str) -> dict[str, Any]:
    """Semantic diff between two frozen report bundles."""
    old_payload = _bundle_report(old)
    new_payload = _bundle_report(new)
    payload = diff_reports(old_payload, new_payload)
    return {
        "old": old,
        "new": new,
        "diff": payload,
        "markdown": render_diff_markdown(payload),
    }


@router.post("/api/stocks/{code}/report")
def generate_report(code: str, payload: ReportRequest) -> Response:
    """產生並回傳個股研究報告（PDF／Markdown／Excel／Word／HTML／PowerPoint）。"""
    document = _build_document(
        code,
        payload.sections,
        payload.title,
        include_charts=payload.format in {"pdf", "docx", "html", "pptx", "json"},
    )
    content, media_type, extension = report_model.render(document, payload.format)
    filename = report_model.report_filename(document, extension)
    fallback = report_model.ascii_filename(document, extension)
    disposition = f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{_quote_filename(filename)}"
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": disposition,
            "Content-Length": str(len(content)),
            "Cache-Control": "no-store",
            "X-Report-ID": document.report_id,
        },
    )


@router.post("/api/stocks/{code}/report/preview")
def preview_report(code: str, payload: ReportPreviewRequest) -> Response:
    """產生 inline HTML 預覽；開啟新分頁檢視，不建立下載檔案。"""
    document = _build_document(
        code,
        payload.sections,
        payload.title,
        include_charts=True,
    )
    content = report_model.render_html(document)
    return Response(
        content=content,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": "inline",
            "Content-Length": str(len(content)),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Report-ID": document.report_id,
        },
    )


def _build_document(
    code: str,
    sections: list[str],
    title: str | None,
    *,
    include_charts: bool,
) -> StockReport:
    """共用報告驗證與資料組裝。"""
    stock = stocks._require_code(code)
    version = stocks._resolve_version(None)
    try:
        section_ids = report_model.normalize_sections(sections)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    resolved_title = (title or "").strip()
    if len(resolved_title) > _MAX_TITLE:
        raise HTTPException(status_code=400, detail=f"報告標題不可超過 {_MAX_TITLE} 字")
    return build_stock_document(
        stock,
        section_ids,
        title=resolved_title,
        version=version,
        include_charts=include_charts,
    )


def _quote_filename(value: str) -> str:
    from urllib.parse import quote

    return quote(value, safe="")


def build_stock_document(
    code: str,
    section_ids: list[str],
    *,
    title: str | None,
    version: str,
    include_charts: bool,
) -> StockReport:
    """組裝單一個股報告；缺資料的章節會保留並標示原因。"""
    data = stocks._data()
    profile = stocks.profile(code, version)
    resolved_title = (title or "").strip() or f"{code} {profile.get('name') or code} 個股研究報告"
    selected = set(section_ids)
    prices = _stock_frame(data["prices"], code, "date")
    revenue = _stock_frame(data["revenue"], code, "revenue_month")
    flows = _stock_frame(data["flows"], code, "date")
    valuation = _stock_frame(data["valuation"], code, "date")
    context = _safe_call(stocks.context, code, version) if selected & {"summary", "price", "swot"} else None
    financial = (
        _safe_call(stocks.financials, code, version)
        if selected & {"summary", "overview", "financials", "risk", "swot", "data_quality"}
        else None
    )
    fundamentals = (
        _safe_call(stocks.fundamentals, code, version) if selected & {"summary", "revenue", "valuation"} else None
    )
    bundle = _Bundle(
        data=data,
        cfg=data["cfg"],
        code=code,
        version=version,
        profile=profile,
        context=context,
        prices=prices,
        revenue=revenue,
        flows=flows,
        valuation=valuation,
        financial=financial,
        fundamentals=fundamentals,
        selected=selected,
        include_charts=include_charts,
    )
    if selected & {"industry", "swot"}:
        bundle.peer_stats = _peer_stats(bundle)

    builders = {
        "summary": _section_summary,
        "overview": _section_overview,
        "price": _section_price,
        "indicators": _section_indicators,
        "revenue": _section_revenue,
        "financials": _section_financials,
        "valuation": _section_valuation,
        "risk": _section_risk,
        "industry": _section_industry,
        "flows": _section_flows,
        "strategies": _section_strategies,
        "events": _section_events,
        "swot": _section_swot,
        "data_quality": _section_data_quality,
        "disclaimer": _section_disclaimer,
    }
    sections = [builders[section_id](bundle) for section_id in section_ids]
    generated_at = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    dataset_as_of = _dataset_as_of(bundle)
    data_as_of = _data_as_of(bundle)
    expected_as_of = _expected_as_of(bundle, today=datetime.now().date())
    hashes = provenance.input_hashes(
        prices=bundle.prices,
        revenue=bundle.revenue,
        flows=bundle.flows,
        valuation=bundle.valuation,
        financial=bundle.financial,
    )
    config_hash = provenance.config_hash()
    git_commit = provenance.git_commit()
    git_dirty = provenance.git_dirty()
    git_diff = provenance.git_diff_sha256() if git_dirty else None
    holdout_policy = provenance.holdout_policy_sha256()
    report_id = provenance.make_report_id(
        {
            "schema_version": provenance.SCHEMA_VERSION,
            "stock_id": code,
            "sections": section_ids,
            "version": version,
            "data_as_of": data_as_of,
            "dataset_as_of": dataset_as_of,
            "input_hashes": hashes,
            "config_hash": config_hash,
            "git_commit": git_commit,
            "git_dirty": git_dirty,
            "git_diff_sha256": git_diff,
            "holdout_policy_sha256": holdout_policy,
        }
    )
    stale_datasets = [
        item.label
        for item in freshness.evaluate(
            dataset_as_of,
            as_of=datetime.now().date(),
            expected_as_of=expected_as_of,
        )
        if item.stale
    ]
    return StockReport(
        stock_id=code,
        name=str(profile.get("name") or code),
        industry=str(profile.get("industry") or "—"),
        market=_market_label(profile.get("market")),
        group="下市" if profile.get("group") == "delisted" else "現行",
        title=resolved_title,
        generated_at=generated_at,
        data_as_of=data_as_of,
        version=version,
        sections=sections,
        source_note=(
            "資料來源：FinMind（歷史行情、月營收、法人、估值、財報）與 TWSE／TPEx "
            "OpenAPI 最新快照混合合併；衍生指標由本機研究管線計算。"
        ),
        disclaimer=_disclaimer_text(),
        schema_version=provenance.SCHEMA_VERSION,
        report_id=report_id,
        snapshot_id=None,
        config_hash=config_hash,
        git_commit=git_commit,
        git_dirty=git_dirty,
        git_diff_sha256=git_diff,
        input_hashes=hashes,
        holdout_policy_sha256=holdout_policy,
        dataset_as_of=dataset_as_of,
        expected_as_of=expected_as_of,
        stale_datasets=stale_datasets,
        freshness_as_of=generated_at[:10],
    )


# ---------------------------------------------------------------------------
# 共用工具


def _safe_call(fn: Any, *args: Any, **kwargs: Any) -> Any | None:
    try:
        return fn(*args, **kwargs)
    except HTTPException as exc:
        if exc.status_code in {404, 409}:
            return None
        raise


def _stock_frame(frame: pd.DataFrame, code: str, date_column: str) -> pd.DataFrame:
    subset = frame.loc[frame["stock_id"].astype(str) == str(code)].copy()
    if date_column in subset.columns:
        subset[date_column] = pd.to_datetime(subset[date_column])
        subset = subset.sort_values(date_column).reset_index(drop=True)
    return subset


def _market_label(value: Any) -> str:
    return {"twse": "上市", "tpex": "上櫃", "rotc": "興櫃"}.get(str(value or "").lower(), str(value or "—"))


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _num(value: Any, digits: int = 2, suffix: str = "") -> str:
    number = _finite(value)
    return "—" if number is None else f"{number:,.{digits}f}{suffix}"


def _pct(value: Any, digits: int = 1, signed: bool = False) -> str:
    number = _finite(value)
    if number is None:
        return "—"
    text = f"{number * 100:,.{digits}f}%"
    return f"+{text}" if signed and number > 0 else text


def _money(value: Any) -> str:
    number = _finite(value)
    if number is None:
        return "—"
    if abs(number) >= 1e12:
        return f"{number / 1e12:,.2f} 兆"
    if abs(number) >= 1e8:
        return f"{number / 1e8:,.2f} 億"
    if abs(number) >= 1e4:
        return f"{number / 1e4:,.1f} 萬"
    return f"{number:,.0f} 元"


def _lots(value: Any) -> str:
    number = _finite(value)
    return "—" if number is None else f"{number / 1000:,.0f} 張"


def _date_text(value: Any) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "—"
    stamp = pd.Timestamp(value)
    return "—" if pd.isna(stamp) else stamp.strftime("%Y-%m-%d")


def _tail_series(prices: pd.DataFrame, column: str = "close_adj", rows: int = 253) -> pd.Series:
    if prices.empty or column not in prices.columns:
        return pd.Series(dtype=float)
    frame = prices.dropna(subset=[column]).tail(rows)
    if frame.empty:
        return pd.Series(dtype=float)
    return pd.Series(frame[column].astype(float).to_numpy(), index=pd.to_datetime(frame["date"]))


def _period_return(series: pd.Series, days: int) -> float | None:
    if len(series) <= days:
        return None
    start = _finite(series.iloc[-1 - days])
    end = _finite(series.iloc[-1])
    if not start or end is None:
        return None
    return end / start - 1.0


def _market_check_dates() -> dict[str, str]:
    """Latest official snapshot dates from .run/history_check.json."""
    path = PROJECT_ROOT / ".run" / "history_check.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    values = {
        "twse": str(payload.get("twse_price_date") or ""),
        "tpex": str(payload.get("tpex_price_date") or ""),
        "revenue": str(payload.get("twse_revenue_month") or ""),
    }
    return {key: value for key, value in values.items() if value}


def _expected_revenue_month(today: date) -> str:
    """Latest revenue month whose conservative announcement date has passed."""
    month_start = today.replace(day=1)
    if today.day >= 11:
        expected = month_start - pd.DateOffset(months=1)
    else:
        expected = month_start - pd.DateOffset(months=2)
    return pd.Timestamp(expected).strftime("%Y-%m-%d")


def _expected_financial_quarter(today: date) -> str:
    """Latest quarter whose statutory reporting deadline has passed (45 days)."""
    candidates: list[pd.Timestamp] = []
    for year in (today.year - 1, today.year):
        for month, day in ((3, 31), (6, 30), (9, 30), (12, 31)):
            quarter_end = pd.Timestamp(year=year, month=month, day=day)
            if (quarter_end + pd.Timedelta(days=45)).date() <= today:
                candidates.append(quarter_end)
    return max(candidates).strftime("%Y-%m-%d") if candidates else "—"


def _expected_as_of(
    bundle: _Bundle,
    *,
    today: date,
) -> dict[str, str]:
    """Expected availability dates used by the freshness table."""
    checked = _market_check_dates()
    market = str(bundle.profile.get("market") or "").lower()
    price_expected = checked.get(market) or checked.get("twse") or checked.get("tpex")
    expected: dict[str, str] = {}
    if price_expected:
        expected.update({"price": price_expected, "flows": price_expected, "valuation": price_expected})
    expected["revenue"] = _expected_revenue_month(today)
    expected["financials"] = _expected_financial_quarter(today)
    return expected


def _dataset_as_of(bundle: _Bundle) -> dict[str, str]:
    """每個資料集各自的截止日；缺資料則不列入。"""
    values: dict[str, str] = {}
    for key, frame, column in (
        ("price", bundle.prices, "date"),
        ("revenue", bundle.revenue, "revenue_month"),
        ("flows", bundle.flows, "date"),
        ("valuation", bundle.valuation, "date"),
    ):
        if not frame.empty and column in frame.columns:
            value = pd.to_datetime(frame[column]).max()
            if pd.notna(value):
                values[key] = pd.Timestamp(value).strftime("%Y-%m-%d")
    periods = (bundle.financial or {}).get("periods") or []
    if periods:
        latest = periods[0].get("date")
        if latest:
            values["financials"] = str(latest)[:10]
    return values


def _data_as_of(bundle: _Bundle) -> str:
    values = [value for value in _dataset_as_of(bundle).values() if value]
    return max(values) if values else "—"


@lru_cache(maxsize=1)
def _pilot_ids() -> frozenset[str]:
    path = PROJECT_ROOT / "config" / "pilot_universe.csv"
    if not path.is_file():
        return frozenset()
    frame = pd.read_csv(path, dtype={"stock_id": "string"})
    return frozenset(frame["stock_id"].astype(str))


@lru_cache(maxsize=1)
def _pilot_meta() -> dict[str, dict[str, str]]:
    path = PROJECT_ROOT / "config" / "pilot_universe.csv"
    if not path.is_file():
        return {}
    frame = pd.read_csv(path, dtype={"stock_id": "string", "selected_as_of": "string"})
    return {
        str(row.stock_id): {
            "selection_reason": str(getattr(row, "selection_reason", "") or ""),
            "selected_as_of": str(getattr(row, "selected_as_of", "") or ""),
        }
        for row in frame.itertuples(index=False)
    }


@lru_cache(maxsize=1)
def _official_profiles() -> pd.DataFrame:
    """TWSE 官方公司基本資料（成立日／上市日）；缺失時回傳空表。"""
    from src.ingest.official_profile import load_profile

    return load_profile()


def _official_date(code: str, column: str) -> str:
    """官方成立日／上市日；找不到就明確顯示未知，不用行情起日代替。"""
    frame = _official_profiles()
    if frame.empty or column not in frame.columns:
        return "未知（待官方來源）"
    rows = frame.loc[frame["stock_id"].astype(str) == str(code)]
    if rows.empty:
        return "未知（待官方來源）"
    value = rows.iloc[0].get(column)
    if value is None or (isinstance(value, float) and math.isnan(value)) or not str(value):
        return "未知（待官方來源）"
    return str(value)[:10]


@lru_cache(maxsize=1)
def _peer_groups() -> dict[str, str]:
    """Curated comparable-company groups; not an official industry taxonomy."""
    path = PROJECT_ROOT / "config" / "peer_groups.csv"
    if not path.is_file():
        return {}
    frame = pd.read_csv(path, dtype={"stock_id": "string"})
    if "stock_id" not in frame.columns or "peer_group" not in frame.columns:
        return {}
    return {
        str(row.stock_id): str(row.peer_group)
        for row in frame.itertuples(index=False)
        if str(getattr(row, "peer_group", "") or "").strip()
    }


def _universe_label(code: str) -> str:
    if code in _pilot_ids():
        return "pilot 97 檔研究樣本"
    return "全市場候選清單（未進入 pilot 研究樣本）"


# ---------------------------------------------------------------------------
# 圖表


def _chart_font() -> str:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from src.report import fonts

    try:
        name = fonts.register_matplotlib_font()
    except FileNotFoundError:
        name = "DejaVu Sans"
    plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return name


def _save_chart(fig: Any, aspect: float) -> bytes:
    import matplotlib.pyplot as plt

    fig.set_size_inches(10, 10 * aspect)
    buffer = BytesIO()
    fig.savefig(buffer, format="png", dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buffer.getvalue()


def _price_chart(prices: pd.DataFrame) -> Chart | None:
    if prices.empty or "close_adj" not in prices.columns:
        return None
    import matplotlib.pyplot as plt

    _chart_font()
    frame = prices.dropna(subset=["close_adj"]).tail(756).copy()
    if len(frame) < 30:
        return None
    frame["date"] = pd.to_datetime(frame["date"])
    frame["ma60"] = frame["close_adj"].rolling(60, min_periods=60).mean()
    fig, ax = plt.subplots()
    ax.plot(frame["date"], frame["close_adj"], color="#0F766E", linewidth=1.4, label="還原收盤價")
    ax.plot(frame["date"], frame["ma60"], color="#F59E0B", linewidth=1.0, label="60 日均線")
    ax.set_title("近三年還原收盤價與 60 日均線", loc="left", fontsize=11, color="#0F172A")
    ax.grid(alpha=0.18)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    ax.tick_params(labelsize=8)
    ax.set_ylabel("價格（元）", fontsize=8)
    return Chart(
        title="股價走勢",
        png=_save_chart(fig, 0.36),
        caption="還原價；資料截至報告產生日。非即時行情。",
        aspect=0.36,
    )


def _revenue_chart(revenue: pd.DataFrame) -> Chart | None:
    if revenue.empty or "revenue" not in revenue.columns:
        return None
    import matplotlib.pyplot as plt

    _chart_font()
    frame = revenue.dropna(subset=["revenue"]).tail(_REVENUE_MONTHS).copy()
    if len(frame) < 6:
        return None
    frame["revenue_month"] = pd.to_datetime(frame["revenue_month"])
    frame["billion"] = frame["revenue"].astype(float) / 1e8
    frame["yoy"] = frame["revenue"].astype(float).pct_change(12, fill_method=None) * 100
    fig, ax = plt.subplots()
    ax.bar(frame["revenue_month"], frame["billion"], width=22, color="#94A3B8", label="月營收（億元）")
    ax.set_ylabel("營收（億元）", fontsize=8)
    ax.tick_params(labelsize=8)
    ax.grid(axis="y", alpha=0.18)
    ax2 = ax.twinx()
    ax2.plot(frame["revenue_month"], frame["yoy"], color="#F59E0B", linewidth=1.3, label="年增率")
    ax2.set_ylabel("年增率（%）", fontsize=8)
    ax2.tick_params(labelsize=8)
    ax.set_title("近 36 個月營收與年增率", loc="left", fontsize=11, color="#0F172A")
    handles1, labels1 = ax.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(handles1 + handles2, labels1 + labels2, frameon=False, fontsize=8, loc="upper left")
    return Chart(
        title="月營收趨勢",
        png=_save_chart(fig, 0.38),
        caption="營收月份為資料源月份；年增率以同月份比較。",
        aspect=0.38,
    )


def _margin_chart(financial: dict[str, Any]) -> Chart | None:
    periods = list(reversed(financial.get("periods") or []))[-12:]
    if len(periods) < 4:
        return None
    import matplotlib.pyplot as plt

    _chart_font()
    frame = pd.DataFrame(periods)
    frame["date"] = pd.to_datetime(frame["date"])
    fig, ax = plt.subplots()
    for column, label, color in (
        ("gross_margin", "毛利率", "#0F766E"),
        ("operating_margin", "營業利益率", "#F59E0B"),
        ("net_margin", "淨利率", "#2563EB"),
    ):
        if column in frame.columns:
            ax.plot(
                frame["date"],
                frame[column].astype(float) * 100,
                marker="o",
                markersize=2.5,
                linewidth=1.2,
                label=label,
                color=color,
            )
    ax.set_ylabel("比率（%）", fontsize=8)
    ax.tick_params(labelsize=8)
    ax.grid(alpha=0.18)
    ax.legend(frameon=False, fontsize=8, loc="best")
    ax.set_title("近 12 季利潤率", loc="left", fontsize=11, color="#0F172A")
    return Chart(
        title="利潤率趨勢",
        png=_save_chart(fig, 0.36),
        caption="季度資料；財報公告日未經逐檔驗證，僅供描述（Q29）。",
        aspect=0.36,
    )


def _valuation_chart(valuation: pd.DataFrame) -> Chart | None:
    if valuation.empty or "date" not in valuation.columns:
        return None
    import matplotlib.pyplot as plt

    _chart_font()
    frame = valuation.dropna(subset=["date"]).tail(756).copy()
    if len(frame) < 60:
        return None
    frame["date"] = pd.to_datetime(frame["date"])
    fig, axes = plt.subplots(1, 2)
    for ax, column, label, color in (
        (axes[0], "per", "本益比 PER", "#0F766E"),
        (axes[1], "pbr", "股價淨值比 PBR", "#2563EB"),
    ):
        series = pd.to_numeric(frame[column], errors="coerce")
        series = series.where(series > 0)
        ax.plot(frame["date"], series, color=color, linewidth=1.0)
        ax.set_title(label, loc="left", fontsize=9)
        ax.grid(alpha=0.18)
        ax.tick_params(labelsize=7)
    fig.tight_layout()
    return Chart(
        title="估值趨勢（近三年）",
        png=_save_chart(fig, 0.32),
        caption="只顯示正值的 PER／PBR；估值為每日快照。",
        aspect=0.32,
    )


def _flows_chart(flows: pd.DataFrame) -> Chart | None:
    if flows.empty or "foreign_net_shares" not in flows.columns:
        return None
    import matplotlib.pyplot as plt

    _chart_font()
    frame = flows.dropna(subset=["date"]).tail(120).copy()
    if len(frame) < 20:
        return None
    frame["date"] = pd.to_datetime(frame["date"])
    frame["foreign_cum"] = frame["foreign_net_shares"].fillna(0).cumsum() / 1000
    frame["trust_cum"] = frame["trust_net_shares"].fillna(0).cumsum() / 1000
    fig, ax = plt.subplots()
    ax.plot(frame["date"], frame["foreign_cum"], color="#0F766E", linewidth=1.4, label="外資累計")
    ax.plot(frame["date"], frame["trust_cum"], color="#F59E0B", linewidth=1.2, label="投信累計")
    ax.axhline(0, color="#94A3B8", linewidth=0.6)
    ax.set_ylabel("累計買賣超（張）", fontsize=8)
    ax.tick_params(labelsize=8)
    ax.grid(alpha=0.18)
    ax.legend(frameon=False, fontsize=8, loc="best")
    ax.set_title("近 120 交易日法人累計買賣超", loc="left", fontsize=11, color="#0F172A")
    return Chart(
        title="法人累計買賣超",
        png=_save_chart(fig, 0.36),
        caption="外資與投信合計；單位為張（1,000 股）。",
        aspect=0.36,
    )


# ---------------------------------------------------------------------------
# 章節


def _section_summary(bundle: _Bundle) -> ReportSection:
    profile = bundle.profile
    context = bundle.context or {}
    latest_price = _latest_price_row(bundle.prices)
    close = _finite(latest_price.get("close_adj")) if latest_price is not None else None
    rel = {item["period"]: item for item in context.get("relative_to_taiex", [])}
    yearly = rel.get("1Y", {})
    revenue = _revenue_records(bundle)
    latest_revenue = revenue[-1] if revenue else {}
    valuation = _latest_valuation(bundle)
    flow = _flow_summary(_flows_frame(bundle), 20)
    financial = bundle.financial or {}
    latest_fin = financial.get("latest") or {}
    ttm = financial.get("ttm") or {}
    fresh = {
        item.key: item
        for item in freshness.evaluate(
            _dataset_as_of(bundle),
            expected_as_of=_expected_as_of(bundle, today=datetime.now().date()),
        )
    }
    financial_item = fresh.get("financials")
    financial_note = f"TTM 至 {ttm.get('date') or latest_fin.get('date') or '—'}"
    if financial_item and financial_item.stale:
        financial_note += f"；落後 {financial_item.lag_days} 天"
    net_margin_ttm = ttm.get("net_margin_ttm")
    if _finite(net_margin_ttm) is None:
        net_margin_ttm = latest_fin.get("net_margin")
    roe_ttm = ttm.get("roe_ttm")
    if _finite(roe_ttm) is None:
        roe_ttm = latest_fin.get("roe")
    metrics = [
        Metric(
            "最新收盤（還原）",
            _num(close, 2, " 元"),
            _date_text(latest_price.get("date")) if latest_price is not None else "—",
        ),
        Metric(
            "近 1 年報酬",
            _pct(yearly.get("stock_return"), 1, True),
            f"TAIEX {_pct(yearly.get('benchmark_return'), 1, True)}",
        ),
        Metric("近 1 年超額", _pct(yearly.get("excess"), 1, True), "相對 TAIEX（含本檔）"),
        Metric(
            "最新可得月營收 YoY",
            _pct(latest_revenue.get("yoy"), 1, True),
            _month_text(latest_revenue.get("revenue_month")),
        ),
        Metric("最新 PER", _num(valuation.get("pe"), 2), _date_text(valuation.get("date"))),
        Metric("最新 PBR", _num(valuation.get("pbr"), 2), _date_text(valuation.get("date"))),
        Metric("20 日外資", _lots(flow.get("foreign")), "買賣超；正數為淨買超"),
        Metric("20 日投信", _lots(flow.get("trust")), "買賣超；正數為淨買超"),
        Metric("最新可得淨利率（TTM）", _pct(net_margin_ttm, 1), financial_note),
    ]
    paragraphs = [
        f"{profile.get('name') or bundle.code}（{bundle.code}）為{profile.get('industry') or '未分類'}類股，"
        f"市場別為{_market_label(profile.get('market'))}。本報告由控制台依所選章節自動彙編，"
        f"結果版本為 {bundle.version}；各資料集截止日不同，請先閱讀資料新鮮度。",
        "摘要只彙整可得數據，缺值以「—」表示；各章節的資料限制與來源請見附錄。",
    ]
    bullets: list[str] = []
    if yearly:
        direction = "高於" if (yearly.get("excess") or 0) >= 0 else "低於"
        bullets.append(
            f"近 1 年股價報酬 {_pct(yearly.get('stock_return'), 1, True)}，"
            f"{direction} TAIEX {abs((yearly.get('excess') or 0) * 100):.1f} 個百分點。"
        )
    if latest_revenue:
        surp_text = _num(latest_revenue.get("surp"), 2, True)
        if surp_text == "—":
            surp_text = "—（2025–2026 不計算）"
        bullets.append(
            f"最新可得月營收 {_money(latest_revenue.get('revenue'))}，"
            f"年增率 {_pct(latest_revenue.get('yoy'), 1, True)}，"
            f"SURP {surp_text}。"
        )
    if latest_fin:
        stale_suffix = (
            f"（財報落後 {financial_item.lag_days} 天，不代表目前季度）"
            if financial_item and financial_item.stale
            else ""
        )
        bullets.append(
            f"財報 {latest_fin.get('date')}：淨利率 TTM {_pct(net_margin_ttm, 1)}、"
            f"ROE TTM {_pct(roe_ttm, 1)}、"
            f"負債比 {_pct(latest_fin.get('debt_ratio'), 1)}{stale_suffix}。"
        )
    if flow:
        bullets.append(
            f"近 20 個交易日外資與投信合計 {_lots((flow.get('foreign') or 0) + (flow.get('trust') or 0))}，"
            f"約占同期成交量 {_pct(flow.get('ratio'), 1, True)}。"
        )
    return ReportSection(
        id="summary",
        title="執行摘要",
        subtitle="以所選章節的可得數據自動彙整；不是評等或投資建議。",
        paragraphs=paragraphs,
        metrics=metrics,
        bullets=bullets,
        notes=["摘要中的數字會隨資料更新與所選章節而改變；請以各章節表格與原始資料為準。"],
    )


def _section_overview(bundle: _Bundle) -> ReportSection:
    profile = bundle.profile
    coverage = profile.get("coverage") or {}
    master = bundle.data["master"]
    master_row = master.loc[master["stock_id"].astype(str) == bundle.code]
    listing = _date_text(master_row["listing_date"].iloc[0]) if len(master_row) else "—"
    delisting = _date_text(master_row["delisting_date"].iloc[0]) if len(master_row) else "—"
    meta = _pilot_meta().get(bundle.code, {})
    reason_value = str(profile.get("selection_reason") or meta.get("selection_reason") or "")
    selected_as_of = profile.get("selected_as_of") or meta.get("selected_as_of")
    reason = {
        "industry_top2": "產業市值前二",
        "mktcap_top30": "市值前 30",
        "random_mid": "中型股隨機",
        "delisted": "下市樣本",
    }.get(reason_value, reason_value or "—")
    fundamentals = [
        ["代號", bundle.code],
        ["名稱", str(profile.get("name") or "—")],
        ["產業", str(profile.get("industry") or "—")],
        ["市場", _market_label(profile.get("market"))],
        ["成立日", _official_date(bundle.code, "founded_date")],
        ["掛牌日", _official_date(bundle.code, "listing_date")],
        ["行情資料起日（近似）", listing],
        ["下市日（近似）", delisting],
        ["群組", "下市" if profile.get("group") == "delisted" else "現行"],
        ["研究宇宙", _universe_label(bundle.code)],
    ]
    coverage_rows = [
        [
            "日行情",
            _date_text(coverage.get("price_start")),
            _date_text(coverage.get("price_end")),
            f"{int(coverage.get('price_days') or 0):,} 筆",
        ],
        [
            "月營收",
            _date_text(bundle.revenue["revenue_month"].min()) if not bundle.revenue.empty else "—",
            _date_text(bundle.revenue["revenue_month"].max()) if not bundle.revenue.empty else "—",
            f"{len(bundle.revenue):,} 筆",
        ],
        [
            "法人",
            _date_text(bundle.flows["date"].min()) if not bundle.flows.empty else "—",
            _date_text(bundle.flows["date"].max()) if not bundle.flows.empty else "—",
            f"{len(bundle.flows):,} 筆",
        ],
        [
            "估值",
            _date_text(bundle.valuation["date"].min()) if not bundle.valuation.empty else "—",
            _date_text(bundle.valuation["date"].max()) if not bundle.valuation.empty else "—",
            f"{len(bundle.valuation):,} 筆",
        ],
        [
            "財報",
            _date_text(bundle.financial.get("periods", [{}])[-1].get("date"))
            if bundle.financial and bundle.financial.get("periods")
            else "—",
            _date_text(bundle.financial.get("periods", [{}])[0].get("date"))
            if bundle.financial and bundle.financial.get("periods")
            else "—",
            f"{len(bundle.financial.get('periods') or []) if bundle.financial else 0:,} 季",
        ],
    ]
    paragraphs = [
        f"{profile.get('name') or bundle.code} 目前屬於 {_universe_label(bundle.code)}。"
        "pilot 研究樣本用於固定的統計檢定；全市場候選清單則用於描述性查詢與資料維護。",
    ]
    if bundle.code not in _pilot_ids():
        paragraphs.append(
            "此標的不在 pilot 97 檔研究樣本內，因此不會出現在 pilot 的 IC、五分組或策略組合統計中；"
            "本報告只整理本機可得資料，不宣稱其具有 pilot 樣本的代表性。"
        )
    notes = [
        "成立日與掛牌日以 TWSE OpenAPI 上市公司基本資料為準；TPEx 或未收錄標的顯示「未知（待官方來源）」。",
        "行情資料起日是行情資料的第一筆日期，不是掛牌日，兩者不可混用。",
        "下市日以最後行情日近似，僅供描述。",
        "資料覆蓋筆數會隨每日更新與 holdout 合併而變動。",
        f"研究樣本入選原因：{reason}（基準日 {_date_text(selected_as_of)}）；屬內部樣本資訊，不是公司基本面評價。",
        "市值＝發行股數 × 最新收盤；TWSE 權重為總市值估算，非自由流通調整，僅供描述。",
    ]
    weight = stock_index_weight(bundle.code)
    metrics = [
        Metric("行情起日", _date_text(coverage.get("price_start")), "日行情"),
        Metric("行情迄日", _date_text(coverage.get("price_end")), "日行情"),
        Metric("行情筆數", f"{int(coverage.get('price_days') or 0):,}", "日頻"),
        Metric("營收筆數", f"{len(bundle.revenue):,}", "月頻"),
        Metric("市值（自算）", _money((weight or {}).get("market_cap_twd")), _date_text((weight or {}).get("as_of"))),
        Metric("TWSE 權重（估）", _pct((weight or {}).get("index_weight"), 1), "總市值，非自由流通"),
    ]
    return ReportSection(
        id="overview",
        title="公司基本資料與資料範圍",
        subtitle="先確認標的身份、市場與資料涵蓋，再閱讀後續章節。",
        paragraphs=paragraphs,
        metrics=metrics,
        tables=[
            ReportTable("基本資料", ["項目", "內容"], fundamentals),
            ReportTable("資料覆蓋", ["資料集", "起日", "迄日", "筆數"], coverage_rows),
        ],
        notes=notes,
    )


def _section_price(bundle: _Bundle) -> ReportSection:
    context = bundle.context
    if not context:
        return _empty_section("price", "股價與市場脈絡", "此標的目前沒有足夠的行情資料。")
    metrics = [
        Metric("最新收盤", _num(context.get("close"), 2, " 元"), _date_text(context.get("as_of"))),
        Metric(
            "52 週高",
            _num((context.get("range_52w") or {}).get("high"), 2, " 元"),
            _date_text((context.get("range_52w") or {}).get("high_date")),
        ),
        Metric(
            "52 週低",
            _num((context.get("range_52w") or {}).get("low"), 2, " 元"),
            _date_text((context.get("range_52w") or {}).get("low_date")),
        ),
        Metric("區間位置", _pct((context.get("range_52w") or {}).get("position"), 1), "0%＝低點；100%＝高點"),
        Metric(
            "20 日均線距離",
            _pct(
                next(
                    (
                        item.get("distance")
                        for item in context.get("above_moving_averages", [])
                        if item.get("window") == 20
                    ),
                    None,
                ),
                1,
                True,
            ),
            "收盤相對均線",
        ),
        Metric(
            "240 日均線距離",
            _pct(
                next(
                    (
                        item.get("distance")
                        for item in context.get("above_moving_averages", [])
                        if item.get("window") == 240
                    ),
                    None,
                ),
                1,
                True,
            ),
            "收盤相對均線",
        ),
    ]
    ma_rows = [
        [
            str(item.get("label") or item.get("window")),
            _num(item.get("value"), 2),
            _pct(item.get("distance"), 1, True),
            "高於" if item.get("above") else "低於",
        ]
        for item in context.get("above_moving_averages", [])
    ]
    rel_rows = [
        [
            item.get("period"),
            _pct(item.get("stock_return"), 1, True),
            _pct(item.get("benchmark_return"), 1, True),
            _pct(item.get("excess"), 1, True),
        ]
        for item in context.get("relative_to_taiex", [])
    ]
    charts = []
    if bundle.include_charts:
        chart = _price_chart(bundle.prices)
        if chart:
            charts.append(chart)
    return ReportSection(
        id="price",
        title="股價與市場脈絡",
        subtitle="還原價與相對大盤的描述性統計；不是技術分析訊號。",
        metrics=metrics,
        tables=[
            ReportTable(
                "均線位置", ["均線", "數值（元）", "距離", "位置"], ma_rows, align=["left", "right", "right", "left"]
            ),
            ReportTable(
                "相對 TAIEX 報酬",
                ["期間", "本檔", "TAIEX", "超額"],
                rel_rows,
                align=["left", "right", "right", "right"],
            ),
        ],
        charts=charts,
        notes=[
            "價格為還原價，非即時行情；與券商／看盤軟體的原始成交價可能不同。",
            "TAIEX 含本檔；超額報酬為描述性，不是 alpha。",
            "長短期報酬以各自最新交易日回推；不同市場的最新日可能不同。",
            "2025–2026 為最終 holdout，此處只作描述性顯示，不用於研究特徵或模型驗證。",
        ]
        + (
            [
                "官方快照：TWSE "
                f"{_market_check_dates().get('twse', '—')}、TPEx {_market_check_dates().get('tpex', '—')}；"
                "跨市場日期不一致時，同業比較需對齊日期。"
            ]
            if _market_check_dates()
            else []
        ),
    )


def _section_indicators(bundle: _Bundle) -> ReportSection:
    payload = _safe_call(stocks.indicators, bundle.code, names="sma,bollinger,kd,rsi,macd,volume_ma", limit=120)
    if not payload or not payload.get("rows"):
        return _empty_section("indicators", "技術指標數據", "此標的目前沒有足夠的價格資料可計算指標。")
    rows = payload["rows"]
    latest = rows[-1]
    params = payload.get("params") or {}
    sma_windows = params.get("sma_windows") or [20, 60]
    sma_rows = [
        [f"SMA {window}", _num(latest.get(f"sma_{window}"), 2), f"{window} 日簡單移動平均"]
        for window in sma_windows
        if f"sma_{window}" in latest
    ]
    boll = params.get("bollinger") or {}
    price_rows = {_date_text(row.get("date")): row for row in bundle.prices.to_dict(orient="records")}
    latest_price = price_rows.get(_date_text(latest.get("date")), {})
    latest_volume = _finite(latest_price.get("volume_shares"))
    volume_ma = _finite(latest.get("volume_ma"))
    latest_close = _finite(latest_price.get("close_adj"))
    indicator_rows = [
        *sma_rows,
        ["布林上軌", _num(latest.get("boll_upper"), 2), f"{boll.get('window', 20)} 日、{boll.get('std', 2)} 倍標準差"],
        ["布林中軌", _num(latest.get("boll_middle"), 2), "移動平均"],
        ["布林下軌", _num(latest.get("boll_lower"), 2), "移動平均減標準差"],
        ["KD K", _num(latest.get("k"), 2), "9,3,3 隨機指標"],
        ["KD D", _num(latest.get("d"), 2), "9,3,3 隨機指標"],
        ["RSI", _num(latest.get("rsi"), 2), "14 日 Wilder 平滑"],
        ["MACD", _num(latest.get("macd"), 3), "12,26,9"],
        ["MACD 訊號線", _num(latest.get("signal"), 3), "MACD 的 9 日 EMA"],
        ["MACD 柱狀", _num(latest.get("histogram"), 3), "MACD − 訊號線"],
        [
            "成交量／20 日均量",
            _num(latest_volume / volume_ma if latest_volume and volume_ma else None, 2, " 倍"),
            "成交量相對均量",
        ],
    ]
    recent_rows = []
    for row in rows[-6:]:
        price_row = price_rows.get(_date_text(row.get("date")), {})
        recent_rows.append(
            [
                _date_text(row.get("date")),
                _num(price_row.get("close_adj"), 2),
                _num(row.get("rsi"), 2),
                _num(row.get("k"), 2),
                _num(row.get("d"), 2),
                _num(row.get("macd"), 3),
                _num(price_row.get("volume_shares"), 0),
            ]
        )
    return ReportSection(
        id="indicators",
        title="技術指標數據",
        subtitle="以還原價計算的最新指標數值；只作描述，不產生交易訊號。",
        paragraphs=[
            f"本節使用控制台設定的指標參數：SMA {', '.join(map(str, sma_windows))}、"
            f"布林 {boll.get('window', 20)}/{boll.get('std', 2)}、KD 9,3,3、RSI 14、MACD 12,26,9。",
        ],
        metrics=[
            Metric("RSI", _num(latest.get("rsi"), 1), "0–100"),
            Metric("KD K", _num(latest.get("k"), 1), "0–100"),
            Metric("KD D", _num(latest.get("d"), 1), "0–100"),
            Metric("MACD 柱狀", _num(latest.get("histogram"), 3), "動能差"),
            Metric(
                "收盤／20 日均線",
                _pct(
                    latest_close / _finite(latest.get("sma_20")) - 1
                    if latest_close and _finite(latest.get("sma_20"))
                    else None,
                    1,
                    True,
                ),
                "均線距離",
            ),
            Metric(
                "成交量／20 日均量",
                _num(latest_volume / volume_ma if latest_volume and volume_ma else None, 2, " 倍"),
                "量能倍數",
            ),
        ],
        tables=[
            ReportTable("最新指標數值", ["指標", "數值", "說明"], indicator_rows, align=["left", "right", "left"]),
            ReportTable(
                "近 6 個交易日",
                ["日期", "收盤", "RSI", "K", "D", "MACD", "成交量"],
                recent_rows,
                align=["left", "right", "right", "right", "right", "right", "right"],
            ),
        ],
        notes=["技術指標只描述歷史價格與量能，不代表未來走勢，也不構成交易訊號。"],
    )


def _section_revenue(bundle: _Bundle) -> ReportSection:
    records = _revenue_records(bundle)
    if not records:
        return _empty_section("revenue", "月營收與 SURP", "此標的目前沒有月營收資料。")
    latest = records[-1]
    prior_year = next(
        (row for row in reversed(records[:-1]) if _month_diff(latest["revenue_month"], row["revenue_month"]) == 12), {}
    )
    last12 = records[-12:]
    positive = sum(1 for row in last12 if (_finite(row.get("yoy")) or 0) > 0)
    yoy_values = [_finite(row.get("yoy")) for row in last12 if _finite(row.get("yoy")) is not None]
    recent_rows = []
    for row in records[-18:][::-1]:
        recent_rows.append(
            [
                _month_text(row.get("revenue_month")),
                _money(row.get("revenue")),
                _pct(row.get("mom"), 1, True),
                _pct(row.get("yoy"), 1, True),
                _num(row.get("surp"), 2, True),
                _date_text(row.get("signal_date")),
            ]
        )
    charts = []
    if bundle.include_charts and bundle.fundamentals is not None:
        revenue_frame = pd.DataFrame(bundle.fundamentals.get("revenue") or [])
        if not revenue_frame.empty:
            chart = _revenue_chart(revenue_frame)
            if chart:
                charts.append(chart)
    metrics = [
        Metric("最新月份", _month_text(latest.get("revenue_month")), "營收月份"),
        Metric("最新月營收", _money(latest.get("revenue")), _date_text(latest.get("signal_date"))),
        Metric("月增率", _pct(latest.get("mom"), 1, True), "相對上月"),
        Metric("年增率", _pct(latest.get("yoy"), 1, True), "相對去年同月"),
        Metric("SURP", _num(latest.get("surp"), 2, True), "研究管線標準化驚喜"),
        Metric(
            "近 12 月平均 YoY", _pct(np.mean(yoy_values) if yoy_values else None, 1, True), f"{positive}/12 個月正成長"
        ),
    ]
    paragraphs = [
        "月營收為資料源月份，並非實際公告日；SURP 依 SPEC v3 主版本定義，"
        "訊號日採次月 10 日之後的下一個交易日（保守估計）。",
    ]
    if prior_year:
        paragraphs.append(
            f"最新月份營收較去年同月 {_pct(latest.get('yoy'), 1, True)}；近 12 個月中有 {positive} 個月年增率為正。"
        )
    return ReportSection(
        id="revenue",
        title="月營收與 SURP",
        subtitle="營收動能與標準化驚喜；訊號日為保守估計，不是實際公告日。",
        paragraphs=paragraphs,
        metrics=metrics,
        tables=[
            ReportTable(
                "近 18 個月營收",
                ["月份", "營收", "MoM", "YoY", "SURP", "保守訊號日"],
                recent_rows,
                align=["left", "right", "right", "right", "right", "left"],
            )
        ],
        charts=charts,
        notes=[
            "SURP 為研究管線輸出；此報告不重新計算另一套公式。",
            "2025–2026 月營收只顯示原始營收與年增率；SURP 不在最終 holdout 上計算，因此最新月份可能為「—」。",
            "營收資料可能含缺月；年增率與 MoM 在缺月時以可得月份計算。",
        ],
    )


def _section_financials(bundle: _Bundle) -> ReportSection:
    financial = bundle.financial
    if not financial or not financial.get("periods"):
        return _empty_section(
            "financials",
            "財務報告與會計報表分析",
            "此標的目前沒有可用的財務報表資料；請先執行財務報表 ingest。",
        )
    periods = financial["periods"]
    latest = financial.get("latest") or {}
    dupont = financial.get("dupont") or {}
    ttm = financial.get("ttm") or {}
    rows = []
    for item in periods[:8]:
        rows.append(
            [
                _date_text(item.get("date")),
                _money(item.get("revenue_twd")),
                _pct(item.get("gross_margin"), 1),
                _pct(item.get("operating_margin"), 1),
                _pct(item.get("net_margin"), 1),
                _num(item.get("eps"), 2),
                _pct(item.get("roe"), 1),
                _pct(item.get("debt_ratio"), 1),
                _num(item.get("current_ratio"), 2),
                _money(item.get("operating_cash_flow_quarterly_twd")),
            ]
        )
    ttm_rows = []
    for item in periods[:4]:
        ttm_rows.append(
            [
                _date_text(item.get("date")),
                _money(item.get("revenue_ttm_twd")),
                _pct(item.get("gross_margin_ttm"), 1),
                _pct(item.get("operating_margin_ttm"), 1),
                _pct(item.get("net_margin_ttm"), 1),
                _num(item.get("eps_ttm"), 2),
                _pct(item.get("roe_ttm"), 1),
                _money(item.get("operating_cash_flow_ttm_twd")),
            ]
        )
    dupont_rows = [
        ["稅負負擔", _num(dupont.get("tax_burden"), 3), "淨利 ÷ 稅前淨利"],
        ["利息負擔", _num(dupont.get("interest_burden"), 3), "稅前淨利 ÷ EBIT"],
        ["EBIT 利潤率", _pct(dupont.get("ebit_margin"), 1), "EBIT ÷ 營收（以營業利益近似）"],
        ["資產週轉", _num(dupont.get("asset_turnover"), 2), "營收 × 4 ÷ 平均資產"],
        ["權益乘數", _num(dupont.get("equity_multiplier"), 2), "平均資產 ÷ 平均權益"],
        ["DuPont ROE", _pct(dupont.get("roe"), 1), "五項乘積"],
    ]
    charts = []
    if bundle.include_charts:
        chart = _margin_chart(financial)
        if chart:
            charts.append(chart)
    metrics = [
        Metric("最新季度", _date_text(latest.get("date")), "期別資料"),
        Metric("營收（單季）", _money(latest.get("revenue_twd")), "單季"),
        Metric("毛利率（單季）", _pct(latest.get("gross_margin"), 1), "單季"),
        Metric("淨利率（單季）", _pct(latest.get("net_margin"), 1), "單季"),
        Metric("ROE（單季年化）", _pct(latest.get("roe"), 1), "單季 × 4"),
        Metric("ROE（TTM）", _pct(ttm.get("roe_ttm"), 1), "近四季合計 ÷ 平均權益"),
        Metric("EPS（TTM）", _num(ttm.get("eps_ttm"), 2), "近四季合計"),
        Metric("營業現金流（TTM）", _money(ttm.get("operating_cash_flow_ttm_twd")), "近四季合計"),
        Metric("資本支出（TTM）", _money(ttm.get("capex_ttm_twd")), "取得不動產、廠房及設備"),
        Metric("自由現金流（TTM）", _money(ttm.get("fcf_ttm_twd")), "營業現金流 − 資本支出"),
        Metric("FCF／淨利（TTM）", _pct(ttm.get("fcf_conversion_ttm"), 1), "現金創造力"),
        Metric("負債比", _pct(latest.get("debt_ratio"), 1), "總負債 ÷ 總資產"),
    ]
    notes = [note for note in (financial.get("notes") or []) if "Sharpe" not in note and "Treynor" not in note]
    fin_fresh = next(
        (
            item
            for item in freshness.evaluate(
                _dataset_as_of(bundle),
                expected_as_of=_expected_as_of(bundle, today=datetime.now().date()),
            )
            if item.key == "financials"
        ),
        None,
    )
    if fin_fresh:
        notes.append(
            f"財報期別截至 {fin_fresh.as_of or '—'}；"
            + (f"落後 {fin_fresh.lag_label}。 " if fin_fresh.stale else "")
            + "公告日未逐檔驗證，僅供描述，不用於回測（Q29）。"
        )
    notes.append("資本支出取「取得不動產、廠房及設備」；FCF＝營業現金流 − 資本支出，未再扣股利。")
    tables = [
        ReportTable(
            "近 8 季財務摘要（單季）",
            ["季度", "營收", "毛利率", "營益率", "淨利率", "EPS", "ROE", "負債比", "流動比", "營業現金流"],
            rows,
            align=["left", "right", "right", "right", "right", "right", "right", "right", "right", "right"],
            note="營業現金流已由年初至今累計差分為單季；ROE 為單季年化。",
        )
    ]
    if ttm_rows:
        tables.append(
            ReportTable(
                "TTM 摘要（近四季）",
                ["截至", "營收 TTM", "毛利率 TTM", "營益率 TTM", "淨利率 TTM", "EPS TTM", "ROE TTM", "營業現金流 TTM"],
                ttm_rows,
                align=["left", "right", "right", "right", "right", "right", "right", "right"],
                note="TTM 需至少 4 季；ROE TTM 分母為期初與期末平均權益。",
            )
        )
    tables.append(
        ReportTable("DuPont 分解（單季）", ["項目", "數值", "定義"], dupont_rows, align=["left", "right", "left"])
    )
    return ReportSection(
        id="financials",
        title="財務報告與會計報表分析",
        subtitle=f"損益、利潤率、DuPont、負債與現金流；期別資料截至 {latest.get('date') or '—'}，未經公告日驗證。",
        paragraphs=[
            "財務數字由 FinMind 三大報表清洗後計算；單季 ROE／ROA／資產週轉以單季值年化，"
            "TTM 為最近四季合計。DuPont 的 EBIT 以營業利益近似。",
            "FinMind 現金流量表為年初至今累計；本報告先差分為單季，再計算 TTM。",
        ],
        metrics=metrics,
        tables=tables,
        charts=charts,
        notes=notes,
    )


def _section_valuation(bundle: _Bundle) -> ReportSection:
    valuation = _valuation_records(bundle)
    if not valuation:
        return _empty_section("valuation", "估值分析", "此標的目前沒有估值資料。")
    latest = valuation[-1]
    stats = _valuation_stats(valuation)
    rows = []
    for key, label in (("pe", "PER"), ("pbr", "PBR"), ("dividend_yield", "殖利率")):
        item = stats.get(key) or {}
        if key == "dividend_yield":
            values = [_pct(item.get(field), 2) for field in ("latest", "low", "median", "high")]
        else:
            values = [_num(item.get(field), 2) for field in ("latest", "low", "median", "high")]
        rows.append([label, *values, _pct(item.get("percentile"), 1)])
    charts = []
    if bundle.include_charts:
        chart = _valuation_chart(bundle.valuation)
        if chart:
            charts.append(chart)
    metrics = [
        Metric("PER", _num(latest.get("pe"), 2), _date_text(latest.get("date"))),
        Metric("PBR", _num(latest.get("pbr"), 2), _date_text(latest.get("date"))),
        Metric("殖利率", _pct(latest.get("dividend_yield"), 2), "現金股利／股價"),
        Metric("盈餘殖利率", _pct(1 / latest["pe"] if _finite(latest.get("pe")) else None, 2), "1 ÷ PER"),
        Metric("估值資料筆數", f"{len(valuation):,}", "日頻"),
    ]
    return ReportSection(
        id="valuation",
        title="估值分析",
        subtitle="PER／PBR／殖利率與自身歷史區間；不提供價格預測。",
        metrics=metrics,
        tables=[
            ReportTable(
                "估值區間（近 3 年）",
                ["指標", "最新", "低點", "中位數", "高點", "目前百分位"],
                rows,
                align=["left", "right", "right", "right", "right", "right"],
                note="百分位以近 3 年可得正值計算；負值或缺失不納入。",
            )
        ],
        charts=charts,
        notes=[
            "估值為每日快照，可能受資料源頻率與除權息影響。",
            "本節不提供價格預測或評價結論。",
        ],
    )


def _section_risk(bundle: _Bundle) -> ReportSection:
    financial = bundle.financial or {}
    risk = financial.get("risk") or {}
    if not risk:
        return _empty_section(
            "risk",
            "風險特徵（描述性）",
            "此標的目前沒有足夠的價格與基準資料可計算風險特徵。",
        )
    adv = _finite(risk.get("adv20_twd"))
    position_pct = (1e8 / adv) if adv and adv > 0 else None
    metrics = [
        Metric("年化波動度", _pct(risk.get("annualized_volatility"), 1), "近 252 交易日"),
        Metric("Beta vs TAIEX", _num(risk.get("beta_vs_taiex"), 2), "近 252 交易日"),
        Metric("最大回撤（窗口）", _pct(risk.get("max_drawdown_window"), 1), "高點到低點"),
        Metric("20 日均額", _money(risk.get("adv20_twd")), "成交金額"),
        Metric("1 億元占 ADV", _pct(position_pct, 2), "1 億元 ÷ 20 日均額"),
        Metric("與 TAIEX 相關性", _num(risk.get("correlation_vs_taiex"), 2), "近 252 交易日"),
    ]
    rows = [
        ["年化波動度", _pct(risk.get("annualized_volatility"), 1), "日報酬標準差 × √252"],
        ["Beta vs TAIEX", _num(risk.get("beta_vs_taiex"), 2), "對 TAIEX 的系統性敏感度"],
        ["與 TAIEX 相關性", _num(risk.get("correlation_vs_taiex"), 2), "近 252 交易日"],
        ["最大回撤（窗口）", _pct(risk.get("max_drawdown_window"), 1), "窗口內高點到低點"],
        ["20 日均額", _money(risk.get("adv20_twd")), "流動性代理"],
        ["1 億元占 ADV", _pct(position_pct, 2), "1 億元 ÷ 20 日均額"],
        ["窗口", f"{int(risk.get('window_days') or 0):,} 交易日", "最近 252 個交易日"],
    ]
    return ReportSection(
        id="risk",
        title="風險特徵（描述性）",
        subtitle="近 252 交易日；營運監控用途，不用於研究驗證、模型選擇或投資建議。",
        paragraphs=[
            "本節只描述近期市場風險與流動性，不預測未來報酬，也不提供單檔 Sharpe、策略年化或回測曲線。",
        ],
        metrics=metrics,
        tables=[ReportTable("風險特徵", ["項目", "數值", "說明"], rows, align=["left", "right", "left"])],
        notes=[
            "窗口為最近 252 個交易日，可能包含 2025–2026 描述性資料；不用於研究驗證或 model_ready 判定。",
            "Beta、波動與相關性以 TAIEX 為基準；TAIEX 含本檔，超額報酬不是 alpha。",
            "最大回撤是窗口內高點到低點，不是未來最大損失預測。",
            "1 億元占 ADV 以 20 日均額估算，不是交易建議或容量結論。",
        ],
    )


def _extreme_return(value: Any, threshold: float = 1.5) -> bool:
    """True when the 1Y return is extreme enough to warrant a manual check."""
    number = _finite(value)
    return number is not None and abs(number) >= float(threshold)


def _low_liquidity(value: Any, threshold: float = 1e8) -> bool:
    """True when 20-day average turnover is below the display threshold."""
    number = _finite(value)
    return number is not None and number < float(threshold)


def _section_industry(bundle: _Bundle) -> ReportSection:
    stats = bundle.peer_stats
    if not stats or not stats.get("rows"):
        return _empty_section("industry", "同業比較", "同產業目前沒有足夠的行情資料可比較。")
    groups = _peer_groups()
    self_group = groups.get(bundle.code)
    all_rows = list(stats["rows"])
    if self_group:
        selected = [row for row in all_rows if groups.get(str(row["stock_id"])) == self_group]
        if len([row for row in selected if row["stock_id"] != bundle.code]) >= 1:
            rows_source = selected
            group_label = self_group
            group_note = "專案維護的可比公司群組"
        else:
            rows_source = all_rows[:13]
            group_label = profile_industry(bundle)
            group_note = "子產業樣本不足，改用產業大分類"
    else:
        rows_source = all_rows[:13]
        group_label = profile_industry(bundle)
        group_note = "未收錄子產業，使用產業大分類"

    rows_source.sort(key=lambda item: (item["stock_id"] != bundle.code, -(item.get("avg_turnover") or 0)))
    threshold = float(bundle.cfg.get("report.peer_flags.extreme_return_1y", 1.5))
    low_liquidity = float(bundle.cfg.get("report.peer_flags.low_liquidity_adv_twd", 1e8))
    peers = [row for row in rows_source if row["stock_id"] != bundle.code]
    extreme_codes = [
        str(row["stock_id"]) for row in peers if _extreme_return(row.get("return_1y"), threshold)
    ]
    low_codes = [
        str(row["stock_id"]) for row in peers if _low_liquidity(row.get("avg_turnover"), low_liquidity)
    ]
    median_peers = [
        row
        for row in peers
        if str(row["stock_id"]) not in set(extreme_codes) | set(low_codes)
    ]
    median_note = "不含本檔；排除 */†"
    if not median_peers:
        median_peers = peers
        median_note = "不含本檔；樣本不足，未排除極端值"
    median = {
        key: _median([row.get(key) for row in median_peers])
        for key in ("return_1y", "revenue_yoy", "pe", "pbr")
    }
    self_row = next((row for row in rows_source if row["stock_id"] == bundle.code), {})
    self_return = _finite(self_row.get("return_1y"))
    median_return = _finite(median.get("return_1y"))
    self_vs_median = self_return - median_return if self_return is not None and median_return is not None else None

    rows = []
    for item in rows_source:
        marker = "（本檔）" if item["stock_id"] == bundle.code else ""
        return_1y = _finite(item.get("return_1y"))
        return_text = _pct(return_1y, 1, True)
        if _extreme_return(return_1y, threshold):
            return_text = f"{return_text} *"
        if _low_liquidity(item.get("avg_turnover"), low_liquidity):
            return_text = f"{return_text} †"
        rows.append(
            [
                groups.get(str(item["stock_id"])) or group_label,
                f"{item['stock_id']} {item.get('name') or ''}{marker}",
                _date_text(item.get("last_date")),
                return_text,
                _money(item.get("avg_turnover")),
                _pct(item.get("revenue_yoy"), 1, True),
                _num(item.get("pe"), 2),
                _num(item.get("pbr"), 2),
            ]
        )
    metrics = [
        Metric("子產業群組", group_label, group_note),
        Metric("同群組檔數", f"{len(rows_source):,}", "含本檔"),
        Metric("本檔近 1 年", _pct(self_return, 1, True), "還原價"),
        Metric("同群組中位 1 年", _pct(median_return, 1, True), median_note),
        Metric("本檔相對同群組", _pct(self_vs_median, 1, True), "1 年報酬差"),
        Metric("本檔 20 日均額", _money(self_row.get("avg_turnover")), "成交金額"),
    ]
    paragraphs = [
        f"本節以「{group_label}」群組比較，共 {len(rows_source):,} 檔有可用行情；"
        "表格先列本檔，其餘依 20 日平均成交金額排序。"
    ]
    return ReportSection(
        id="industry",
        title="同業比較",
        subtitle="同子產業報酬、營收與估值對照；群組為專案維護的可比清單，不是官方產業分類。",
        paragraphs=paragraphs,
        metrics=metrics,
        tables=[
            ReportTable(
                "同業比較",
                ["群組", "標的", "資料日", "1Y", "20 日均額", "營收 YoY", "PER", "PBR"],
                rows,
                align=["left", "left", "left", "right", "right", "right", "right", "right"],
                note="各標的使用各自最新可得日期；比較前先確認資料日欄。營收 YoY 為最新月營收相對去年同月。",
            )
        ],
        notes=[
            "群組來源：config/peer_groups.csv，依主要業務人工維護；不是官方產業分類，也不是供應鏈關係。",
            "各標的資料日可能不同；本表保留資料日欄，不強制對齊。",
            "未收錄子產業的標的以產業大分類比較，並在群組欄標示。",
            "本節不推論上中下游位置，也不把同產業直接視為供應鏈關係。",
            "同群組中位數排除 1Y 極端值（*）與低流動性（†）標的，避免中位數被單一極端值扭曲。",
        ]
        + (
            [
                f"1Y 絕對報酬 ≥ {threshold:.0%} 以 * 標記："
                + "、".join(extreme_codes)
                + "；請回原始價格與公司行動核對極端值。"
            ]
            if extreme_codes
            else []
        )
        + (
            [
                f"20 日均額 < {low_liquidity / 1e8:.1f} 億元以 † 標記："
                + "、".join(low_codes)
                + "；不納入中位數。"
            ]
            if low_codes
            else []
        ),
    )


def profile_industry(bundle: _Bundle) -> str:
    return str(bundle.profile.get("industry") or "—")


def _section_flows(bundle: _Bundle) -> ReportSection:
    flows = _flows_frame(bundle)
    if flows.empty:
        return _empty_section("flows", "籌碼面與法人買賣超", "此標的目前沒有法人買賣超資料。")
    summary20 = _flow_summary(flows, 20)
    summary60 = _flow_summary(flows, 60)
    latest = flows.iloc[-1]
    rows = []
    for row in flows.tail(10).iloc[::-1].itertuples(index=False):
        rows.append(
            [
                _date_text(row.date),
                _lots(row.foreign_net_shares),
                _lots(row.trust_net_shares),
                _lots((_finite(row.foreign_net_shares) or 0) + (_finite(row.trust_net_shares) or 0)),
                _num(getattr(row, "close_adj", None), 2),
            ]
        )
    charts = []
    if bundle.include_charts:
        chart = _flows_chart(flows)
        if chart:
            charts.append(chart)
    return ReportSection(
        id="flows",
        title="籌碼面與法人買賣超",
        subtitle="外資與投信的近期買賣超；單位為張，僅供描述。",
        paragraphs=[
            "買賣超為資料源每日申報的持股變化；本節只呈現歷史籌碼，不解讀為交易訊號。",
        ],
        metrics=[
            Metric("20 日外資", _lots(summary20.get("foreign")), "淨買賣超"),
            Metric("20 日投信", _lots(summary20.get("trust")), "淨買賣超"),
            Metric(
                "20 日合計",
                _lots((summary20.get("foreign") or 0) + (summary20.get("trust") or 0)),
                f"占成交量 {_pct(summary20.get('ratio'), 1, True)}",
            ),
            Metric("60 日外資", _lots(summary60.get("foreign")), "淨買賣超"),
            Metric("60 日投信", _lots(summary60.get("trust")), "淨買賣超"),
            Metric("最新資料日", _date_text(latest.get("date")), "法人資料"),
        ],
        tables=[
            ReportTable(
                "近 10 個交易日",
                ["日期", "外資", "投信", "合計", "收盤"],
                rows,
                align=["left", "right", "right", "right", "right"],
            )
        ],
        charts=charts,
        notes=[
            "只含外資與投信，資料源未提供自營商明細。",
            "占比以同期成交量為分母；成交量可能受當日交易結構影響。",
        ],
    )


def _section_strategies(bundle: _Bundle) -> ReportSection:
    ranking = _strategy_ranking(bundle)
    if not ranking:
        return _empty_section("strategies", "指標數據與歷史回測排名策略", "目前沒有可用的策略回測結果。")
    top = ranking[:3]
    rows = []
    for rank, item in enumerate(top, start=1):
        overall = item.get("overall") or {}
        rows.append(
            [
                str(rank),
                item["label"],
                item.get("category") or "—",
                _num(overall.get("sharpe"), 2),
                _pct(overall.get("annualized_return"), 1, True),
                _pct(overall.get("max_drawdown"), 1),
                item.get("grade") or "—",
            ]
        )
    signal_rows = []
    for item in top:
        payload = _safe_call(stocks.stock_signals, bundle.code, item["key"])
        if not payload:
            signal_rows.append([item["label"], "—", "—", "—", "—", "—"])
            continue
        events: list[tuple[str, str]] = []
        for event_date in payload.get("entries", []):
            events.append((str(event_date), "進場"))
        for event_date in payload.get("exits", []):
            events.append((str(event_date), "出場"))
        events.sort(key=lambda value: value[0])
        latest = events[-1] if events else ("—", "—")
        stats = payload.get("stats") or {}
        signal_rows.append(
            [
                item["label"],
                "持有" if stats.get("latest_position") == 1 else "空手",
                latest[0],
                latest[1],
                str(stats.get("n_entries") or 0),
                _num(stats.get("avg_holding_days"), 1),
            ]
        )
    descriptions = [f"{item['label']}：{item['description']}" for item in top]
    return ReportSection(
        id="strategies",
        title="指標數據與歷史回測排名策略",
        subtitle="pilot 宇宙等權組合層級的策略排名，以及本檔目前訊號狀態。",
        paragraphs=[
            "策略排名以 pilot 97 檔研究樣本、2013–2024 年的等權 long/flat 組合計算，"
            "依 Sharpe 由高到低取前 3 名。這些數字是組合層級，不是本檔的個股績效。",
            "本檔訊號只列出進出場日期、持有狀態與持有天數，不提供個股報酬、年化或回測曲線。",
        ],
        metrics=[
            Metric("策略樣本", "pilot 97 檔", "2013–2024"),
            Metric("排名指標", "Sharpe", "組合層級"),
            Metric("第一名", top[0]["label"] if top else "—", top[0].get("grade") if top else "—"),
            Metric("本檔可用策略", str(sum(1 for row in signal_rows if row[1] != "—")), "最近訊號"),
        ],
        tables=[
            ReportTable(
                "策略排名（pilot 宇宙等權組合）",
                ["排名", "策略", "類別", "Sharpe", "年化", "最大回撤", "等級"],
                rows,
                align=["left", "left", "left", "right", "right", "right", "left"],
                note="年化與 Sharpe 為 pilot 組合層級，扣除交易成本；不是本檔單一個股績效。",
            ),
            ReportTable(
                "本檔目前訊號狀態",
                ["策略", "狀態", "最近訊號日", "訊號", "進場次數", "平均持有天數"],
                signal_rows,
                align=["left", "left", "left", "left", "right", "right"],
                note="只列訊號與持有統計，不列個股報酬或績效。",
            ),
        ],
        bullets=descriptions,
        notes=[
            "策略績效為 pilot 宇宙等權組合層級，會隨策略參數與資料版本改變。",
            "本節不提供個股層級的風險調整績效、策略報酬或回測曲線。",
        ],
    )


def _section_events(bundle: _Bundle) -> ReportSection:
    payload = _safe_call(stocks.events, bundle.code, bundle.version)
    if not payload or not payload.get("items"):
        return _empty_section("events", "近期事件時間軸", "此標的目前沒有可列示的事件。")
    items = payload["items"]
    rows = []
    for item in items[-20:][::-1]:
        detail = item.get("label") or item.get("type") or "—"
        if item.get("type") == "revenue":
            yoy = _pct(item.get("yoy"), 1, True)
            surp = _num(item.get("surp"), 2, True)
            detail = f"月營收 {_money(item.get('revenue'))}；YoY {yoy}；SURP {surp}"
        rows.append(
            [
                _date_text(item.get("date")),
                str(item.get("type") or "—"),
                detail,
                "是" if item.get("q5") else "—",
            ]
        )
    return ReportSection(
        id="events",
        title="近期事件時間軸",
        subtitle="營收保守估計日、開盤漲跌停、爆量與下市事件。",
        metrics=[
            Metric("事件筆數", f"{len(items):,}", "全部可得事件"),
            Metric("最近事件", _date_text(items[-1].get("date")) if items else "—", "時間軸"),
        ],
        tables=[
            ReportTable(
                "最近 20 筆事件", ["日期", "類型", "說明", "Q5 入選"], rows, align=["left", "left", "left", "left"]
            )
        ],
        notes=["事件日期用於描述；月營收事件為保守估計日，不是實際公告日。"],
    )


def _section_swot(bundle: _Bundle) -> ReportSection:
    observations = _swot_observations(bundle)
    rows = [
        [
            quadrant,
            "；".join(values)
            if values
            else (
                "目前可驗證資料未顯示明顯負向項目；不代表不存在。"
                if "負向" in quadrant
                else "目前可驗證資料未顯示明顯風險項目；不代表不存在。"
                if "風險" in quadrant
                else "目前可驗證資料未顯示明顯項目；不代表不存在。"
            ),
        ]
        for quadrant, values in observations.items()
    ]
    return ReportSection(
        id="swot",
        title="長期觀察與量化檢核（非 SWOT）",
        subtitle="由可驗證的描述統計整理；不是質化 SWOT、預測、評等或投資建議。",
        paragraphs=[
            _long_term_paragraph(bundle),
            "以下觀察由規則化條件產生：營收成長、利潤率、ROE、負債、現金流、估值百分位、"
            "波動度與市場位置。它不含管理層訪談、訂單能見度、競爭格局或法規變化等質化研究。",
        ],
        tables=[
            ReportTable(
                "量化觀察清單",
                ["面向", "觀察"],
                rows,
                note="每個面向最多列 5 項；未列項目不代表不存在。估值百分位只是位置描述，不是便宜或貴的結論。",
            )
        ],
        notes=[
            "低 PER／PBR 百分位可能反映成長放緩、景氣循環或會計因素，不能直接解讀為機會。",
            "法人賣超只列一次，放在風險觀察；不再重複列為弱勢與威脅。",
            "若需要完整產業鏈與質化研究，應另建可驗證資料源與研究流程。",
        ],
    )


def _section_data_quality(bundle: _Bundle) -> ReportSection:
    coverage = bundle.profile.get("coverage") or {}
    dataset_as_of = _dataset_as_of(bundle)
    fresh = {
        item.key: item
        for item in freshness.evaluate(
            dataset_as_of,
            expected_as_of=_expected_as_of(bundle, today=datetime.now().date()),
        )
    }

    def freshness_cells(key: str) -> list[str]:
        item = fresh.get(key)
        if item is None:
            return ["—", "—", "—"]
        return [item.expected_as_of or "—", item.lag_label, "落後" if item.stale else "正常"]

    rows = [
        [
            "日行情",
            _date_text(coverage.get("price_start")),
            _date_text(coverage.get("price_end")),
            f"{int(coverage.get('price_days') or 0):,}",
            *freshness_cells("price"),
            "還原價；含 2025–2026 描述性資料",
        ],
        [
            "月營收",
            _date_text(bundle.revenue["revenue_month"].min()) if not bundle.revenue.empty else "—",
            _date_text(bundle.revenue["revenue_month"].max()) if not bundle.revenue.empty else "—",
            f"{len(bundle.revenue):,}",
            *freshness_cells("revenue"),
            "月頻；公告日未逐檔驗證",
        ],
        [
            "法人",
            _date_text(bundle.flows["date"].min()) if not bundle.flows.empty else "—",
            _date_text(bundle.flows["date"].max()) if not bundle.flows.empty else "—",
            f"{len(bundle.flows):,}",
            *freshness_cells("flows"),
            "外資與投信",
        ],
        [
            "估值",
            _date_text(bundle.valuation["date"].min()) if not bundle.valuation.empty else "—",
            _date_text(bundle.valuation["date"].max()) if not bundle.valuation.empty else "—",
            f"{len(bundle.valuation):,}",
            *freshness_cells("valuation"),
            "PER／PBR／殖利率",
        ],
        [
            "財報",
            _date_text(bundle.financial.get("periods", [{}])[-1].get("date"))
            if bundle.financial and bundle.financial.get("periods")
            else "—",
            _date_text(bundle.financial.get("periods", [{}])[0].get("date"))
            if bundle.financial and bundle.financial.get("periods")
            else "—",
            f"{len(bundle.financial.get('periods') or []) if bundle.financial else 0:,}",
            *freshness_cells("financials"),
            "季度；公告日未驗證（Q29）",
        ],
    ]
    missing = []
    if bundle.prices.empty:
        missing.append("沒有日行情")
    if bundle.revenue.empty:
        missing.append("沒有月營收")
    if bundle.flows.empty:
        missing.append("沒有法人資料")
    if bundle.valuation.empty:
        missing.append("沒有估值資料")
    if not bundle.financial or not bundle.financial.get("periods"):
        missing.append("沒有財報")
    return ReportSection(
        id="data_quality",
        title="資料涵蓋、來源與限制",
        subtitle="閱讀數字前先確認資料邊界；缺值不補零、不推估。",
        paragraphs=[
            "本報告的資料來源為 FinMind 歷史資料與 TWSE／TPEx OpenAPI 最新快照的混合合併；"
            "最新快照只追加新日期或新月份，同鍵差異保留原值並記錄 conflict。",
            "2025–2026 為最終 holdout，僅在本機描述性頁面與報告中顯示；"
            "不得進入研究特徵、風險模型、候選評估或 holdout 驗證。",
        ],
        metrics=[
            Metric("資料截至", _data_as_of(bundle), "各資料集可能不同"),
            Metric("行情筆數", f"{len(bundle.prices):,}", "日頻"),
            Metric(
                "財報季數", f"{len(bundle.financial.get('periods') or []) if bundle.financial else 0:,}", "最近 12 季"
            ),
            Metric(
                "落後資料集",
                f"{sum(1 for item in fresh.values() if item.stale)} / {len(fresh)}",
                "未達預期日期",
            ),
        ],
        tables=[
            ReportTable(
                "資料涵蓋",
                ["資料集", "起日", "迄日", "筆數", "預期", "落後", "狀態", "備註"],
                rows,
                align=["left", "left", "left", "right", "left", "right", "left", "left"],
            )
        ],
        bullets=(
            [f"資料落後：{label}" for label in (item.label for item in fresh.values() if item.stale)]
            + missing
        )
        or ["主要資料集皆有資料；仍可能有個別缺日或缺月。"],
        notes=[
            "原始資料、授權與已知限制見 docs/DATA_SOURCES.md、docs/DATA_TERMS.md、docs/HYBRID_DATA_SOURCES.md。",
            "本報告不補值、不插補、不把缺值視為 0。",
            "新鮮度門檻為顯示層設定（config/report.yaml），不是研究參數；月營收落後以次月 10 日保守可用日計算。",
            "市值＝發行股數 × 最新收盤；TWSE 權重為總市值估算，非自由流通調整。",
        ]
        + (
            ["此標的已下市；價格與財報可能止於下市前，新鮮度落後不代表資料缺漏。"]
            if bundle.profile.get("group") == "delisted"
            else []
        ),
    )


def _section_disclaimer(bundle: _Bundle) -> ReportSection:
    return ReportSection(
        id="disclaimer",
        title="免責聲明",
        subtitle="研究用途；不是交易要約或投資建議。",
        paragraphs=[_disclaimer_text()],
        bullets=[
            "個股章節只呈現描述性統計與歷史資料，不提供個股層級的風險調整績效或策略報酬曲線。",
            "策略章節的績效數字均為 pilot 宇宙等權組合層級，不代表本檔的個股績效。",
            "財務報表為期別資料，資料源未提供可驗證公告日，僅供描述，不用於回測。",
            "2025–2026 為最終 holdout，僅作描述性顯示，不進入研究特徵、風險模型或 holdout 驗證。",
        ],
        notes=["使用前請回到原始資料、SPEC 與 open questions 核對。"],
    )


def _disclaimer_text() -> str:
    return (
        "本文件由量化智研 Quant Intelligence 研究控制台自動產生，僅供研究、教學與資訊整理使用。"
        "本文件不構成任何證券之交易要約或投資建議，亦不提供價格預測。"
        "所有數字均可能含缺值、來源差異與還原價誤差；使用者應自行核對原始資料。"
    )


def _empty_section(section_id: str, title: str, message: str) -> ReportSection:
    return ReportSection(
        id=section_id,
        title=title,
        subtitle="目前無可用資料",
        paragraphs=[message],
        notes=["此章節保留在報告中，以便閱讀者知道資料缺口，而不是被悄悄省略。"],
    )


# ---------------------------------------------------------------------------
# 資料整理


def _latest_price_row(prices: pd.DataFrame) -> dict[str, Any] | None:
    if prices.empty:
        return None
    row = prices.dropna(subset=["close_adj"]).tail(1)
    if row.empty:
        return None
    return row.iloc[0].to_dict()


def _month_text(value: Any) -> str:
    if value is None:
        return "—"
    stamp = pd.Timestamp(value)
    return "—" if pd.isna(stamp) else stamp.strftime("%Y-%m")


def _month_diff(left: Any, right: Any) -> int | None:
    try:
        return (pd.Timestamp(left).year - pd.Timestamp(right).year) * 12 + (
            pd.Timestamp(left).month - pd.Timestamp(right).month
        )
    except (TypeError, ValueError):
        return None


def _revenue_records(bundle: _Bundle) -> list[dict[str, Any]]:
    if bundle.fundamentals and bundle.fundamentals.get("revenue"):
        rows = [dict(item) for item in bundle.fundamentals["revenue"]]
    else:
        rows = []
        for row in bundle.revenue.itertuples(index=False):
            rows.append(
                {
                    "revenue_month": _date_text(row.revenue_month),
                    "revenue": _finite(row.revenue),
                    "yoy": None,
                    "surp": None,
                }
            )
    rows.sort(key=lambda item: str(item.get("revenue_month") or ""))
    by_month = {pd.Timestamp(row["revenue_month"]).strftime("%Y-%m"): _finite(row.get("revenue")) for row in rows}
    for index, row in enumerate(rows):
        row["mom"] = None
        if index:
            current = _finite(row.get("revenue"))
            previous = _finite(rows[index - 1].get("revenue"))
            if current is not None and previous:
                row["mom"] = current / previous - 1.0
        if _finite(row.get("yoy")) is None:
            month = pd.Timestamp(row["revenue_month"])
            target = (month - pd.DateOffset(years=1)).strftime("%Y-%m")
            before = by_month.get(target)
            current = _finite(row.get("revenue"))
            if before and current is not None:
                row["yoy"] = current / before - 1.0
    signals = {}
    if not bundle.data["events"].empty:
        subset = bundle.data["events"].loc[bundle.data["events"]["stock_id"].astype(str) == bundle.code]
        for item in subset.itertuples(index=False):
            month = pd.Timestamp(item.revenue_month).strftime("%Y-%m-%d")
            signals[month] = _date_text(item.signal_date)
    for row in rows:
        month = pd.Timestamp(row["revenue_month"]).strftime("%Y-%m-%d")
        row["signal_date"] = signals.get(month)
    return rows


def _latest_valuation(bundle: _Bundle) -> dict[str, Any]:
    financial = bundle.financial or {}
    if financial.get("valuation"):
        return dict(financial["valuation"])
    records = _valuation_records(bundle)
    return records[-1] if records else {}


def _valuation_records(bundle: _Bundle) -> list[dict[str, Any]]:
    if bundle.fundamentals and bundle.fundamentals.get("valuation"):
        rows = []
        for item in bundle.fundamentals["valuation"]:
            row = dict(item)
            if "pe" not in row and "per" in row:
                row["pe"] = row.pop("per")
            rows.append(row)
        rows.sort(key=lambda item: str(item.get("date") or ""))
        return rows
    rows = []
    for row in bundle.valuation.itertuples(index=False):
        rows.append(
            {
                "date": _date_text(row.date),
                "pbr": _finite(row.pbr),
                "pe": _finite(row.per),
                "dividend_yield": (_finite(row.dividend_yield) or 0.0) / 100.0
                if _finite(row.dividend_yield) is not None
                else None,
            }
        )
    return rows


def _valuation_stats(records: list[dict[str, Any]]) -> dict[str, dict[str, float | None]]:
    if not records:
        return {}
    frame = pd.DataFrame(records)
    if "date" in frame.columns:
        dates = pd.to_datetime(frame["date"], errors="coerce")
        if dates.notna().any():
            latest_date = dates.max()
            frame = frame.loc[dates >= latest_date - pd.DateOffset(years=3)]
    stats: dict[str, dict[str, float | None]] = {}
    for key in ("pe", "pbr", "dividend_yield"):
        if key not in frame.columns:
            stats[key] = {}
            continue
        series = pd.to_numeric(frame[key], errors="coerce")
        if key in {"pe", "pbr"}:
            series = series.where(series > 0)
        series = series.dropna()
        if series.empty:
            stats[key] = {}
            continue
        latest = _finite(series.iloc[-1])
        low = _finite(series.min())
        high = _finite(series.max())
        median = _finite(series.median())
        percentile = None if latest is None else float((series <= latest).mean())
        stats[key] = {
            "latest": latest,
            "low": low,
            "high": high,
            "median": median,
            "percentile": percentile,
        }
    return stats


def _flows_frame(bundle: _Bundle) -> pd.DataFrame:
    """法人資料加上同日的收盤價與成交量；缺日保留缺值。"""
    flows = bundle.flows.copy()
    if flows.empty or bundle.prices.empty:
        return flows
    columns = ["date"]
    for column in ("close_adj", "volume_shares"):
        if column in bundle.prices.columns:
            columns.append(column)
    prices = bundle.prices.loc[:, columns].copy()
    return flows.merge(prices, on="date", how="left", suffixes=("", "_price"))


def _flow_summary(flows: pd.DataFrame, window: int) -> dict[str, float | None]:
    if flows.empty:
        return {}
    frame = flows.tail(window)
    foreign = float(frame["foreign_net_shares"].fillna(0).sum())
    trust = float(frame["trust_net_shares"].fillna(0).sum())
    volume = float(frame["volume_shares"].fillna(0).sum()) if "volume_shares" in frame.columns else 0.0
    ratio = (foreign + trust) / volume if volume else None
    return {"foreign": foreign, "trust": trust, "ratio": ratio}


def _peer_stats(bundle: _Bundle) -> dict[str, Any]:
    universe = bundle.data["universe"]
    industry = str(bundle.profile.get("industry") or "")
    groups = _peer_groups()
    self_group = groups.get(bundle.code)
    group_ids = {
        stock_id for stock_id, group in groups.items() if self_group and group == self_group
    }
    same_industry = universe["industry"].fillna("").astype(str) == industry
    in_group = universe["stock_id"].astype(str).isin(group_ids)
    candidates = universe.loc[(same_industry | in_group) & (universe["stock_id"].astype(str) != bundle.code)]
    peer_ids = [str(value) for value in candidates["stock_id"].astype(str).unique()]
    stock_ids = [bundle.code, *peer_ids]
    wanted = set(stock_ids)
    price_source = bundle.data["prices"].loc[bundle.data["prices"]["stock_id"].astype(str).isin(wanted)]
    revenue_source = bundle.data["revenue"].loc[bundle.data["revenue"]["stock_id"].astype(str).isin(wanted)]
    valuation_source = bundle.data["valuation"].loc[bundle.data["valuation"]["stock_id"].astype(str).isin(wanted)]
    price_groups = {
        str(key): value.sort_values("date") for key, value in price_source.groupby(price_source["stock_id"].astype(str))
    }
    revenue_groups = {
        str(key): value.sort_values("revenue_month")
        for key, value in revenue_source.groupby(revenue_source["stock_id"].astype(str))
    }
    valuation_groups = {
        str(key): value.assign(date=pd.to_datetime(value["date"])).sort_values("date")
        for key, value in valuation_source.groupby(valuation_source["stock_id"].astype(str))
    }
    names = dict(zip(universe["stock_id"].astype(str), universe["name"], strict=False))
    rows = []
    for stock_id in stock_ids:
        prices = price_groups.get(stock_id, pd.DataFrame())
        if prices.empty:
            continue
        series = _tail_series(prices, "close_adj", 253)
        if series.empty:
            continue
        latest_date = series.index[-1]
        avg_turnover = float(prices["turnover_twd"].tail(20).mean()) if "turnover_twd" in prices.columns else None
        revenue_yoy = _latest_revenue_yoy(revenue_groups.get(stock_id, pd.DataFrame()))
        valuation = _latest_peer_valuation(valuation_groups.get(stock_id, pd.DataFrame()))
        rows.append(
            {
                "stock_id": stock_id,
                "name": str(names.get(stock_id) or ""),
                "last_date": latest_date,
                "return_1m": _period_return(series, 21),
                "return_3m": _period_return(series, 63),
                "return_1y": _period_return(series, 252),
                "avg_turnover": avg_turnover,
                "revenue_yoy": revenue_yoy,
                "pe": valuation.get("pe"),
                "pbr": valuation.get("pbr"),
            }
        )
    if not rows:
        return {}
    rows.sort(key=lambda item: (item["stock_id"] != bundle.code, -(item.get("avg_turnover") or 0)))
    peers = [row for row in rows if row["stock_id"] != bundle.code]
    median = {
        key: _median([row.get(key) for row in peers])
        for key in ("return_1m", "return_3m", "return_1y", "revenue_yoy", "pe", "pbr")
    }
    self_row = next((row for row in rows if row["stock_id"] == bundle.code), {})
    self_return = _finite(self_row.get("return_1y"))
    median_return = _finite(median.get("return_1y"))
    return {
        "rows": rows,
        "count": len(rows),
        "median": median,
        "self_return_1y": self_return,
        "self_vs_median": (self_return - median_return)
        if self_return is not None and median_return is not None
        else None,
        "self_turnover": self_row.get("avg_turnover"),
    }


def _latest_revenue_yoy(revenue: pd.DataFrame) -> float | None:
    if revenue.empty:
        return None
    frame = revenue.dropna(subset=["revenue"]).sort_values("revenue_month")
    if len(frame) < 2:
        return None
    latest = frame.iloc[-1]
    latest_month = pd.Timestamp(latest["revenue_month"])
    target = latest_month - pd.DateOffset(years=1)
    previous = frame.loc[frame["revenue_month"] == target]
    if previous.empty:
        return None
    before = _finite(previous["revenue"].iloc[-1])
    current = _finite(latest["revenue"])
    if not before or current is None:
        return None
    return current / before - 1.0


def _latest_peer_valuation(frame: pd.DataFrame) -> dict[str, float | None]:
    if frame.empty:
        return {}
    row = frame.sort_values("date").iloc[-1]
    return {"pe": _finite(row.get("per")), "pbr": _finite(row.get("pbr"))}


def _median(values: list[Any]) -> float | None:
    clean = [_finite(value) for value in values]
    clean = [value for value in clean if value is not None]
    return float(np.median(clean)) if clean else None


def _swot_observations(bundle: _Bundle) -> dict[str, list[str]]:
    """規則化觀察；刻意不使用「優勢／弱勢／機會／威脅」的投資結論語言。"""
    financial = bundle.financial or {}
    latest = financial.get("latest") or {}
    ttm = financial.get("ttm") or {}
    latest_label = _date_text(latest.get("date"))
    roe_value = ttm.get("roe_ttm")
    if _finite(roe_value) is None:
        roe_value = latest.get("roe")
    net_margin_value = ttm.get("net_margin_ttm")
    if _finite(net_margin_value) is None:
        net_margin_value = latest.get("net_margin")
    valuation = _valuation_stats(_valuation_records(bundle))
    context = bundle.context or {}
    yearly = {item["period"]: item for item in context.get("relative_to_taiex", [])}.get("1Y", {})
    revenue = _revenue_records(bundle)
    latest_revenue = revenue[-1] if revenue else {}
    flow = _flow_summary(_flows_frame(bundle), 20)
    positive: list[str] = []
    negative: list[str] = []
    position: list[str] = []
    risk: list[str] = []
    if (_finite(latest_revenue.get("yoy")) or 0) > 0:
        positive.append(f"最新可得月營收年增 {_pct(latest_revenue.get('yoy'), 1, True)}")
    elif _finite(latest_revenue.get("yoy")) is not None:
        negative.append(f"最新可得月營收年增 {_pct(latest_revenue.get('yoy'), 1, True)}")
    if (_finite(roe_value) or 0) > 0.1:
        positive.append(f"{latest_label} ROE TTM {_pct(roe_value, 1)}")
    elif _finite(roe_value) is not None:
        negative.append(f"{latest_label} ROE TTM {_pct(roe_value, 1)}")
    if (_finite(net_margin_value) or 0) > 0.1:
        positive.append(f"{latest_label} 淨利率 TTM {_pct(net_margin_value, 1)}")
    elif _finite(net_margin_value) is not None:
        negative.append(f"{latest_label} 淨利率 TTM {_pct(net_margin_value, 1)}")
    if (_finite(latest.get("debt_ratio")) or 1) < 0.5:
        positive.append(f"{latest_label} 負債比 {_pct(latest.get('debt_ratio'), 1)}")
    elif _finite(latest.get("debt_ratio")) is not None:
        negative.append(f"{latest_label} 負債比 {_pct(latest.get('debt_ratio'), 1)}")
    if (_finite(latest.get("operating_cash_flow_twd")) or 0) > 0:
        positive.append(f"{latest_label} 營業現金流為正")
    elif _finite(latest.get("operating_cash_flow_twd")) is not None:
        negative.append(f"{latest_label} 營業現金流為負")
    if (_finite(yearly.get("excess")) or 0) > 0:
        positive.append(f"近 1 年相對 TAIEX 超額 {_pct(yearly.get('excess'), 1, True)}")
    elif _finite(yearly.get("excess")) is not None:
        negative.append(f"近 1 年相對 TAIEX 超額 {_pct(yearly.get('excess'), 1, True)}")
    if (_finite(latest.get("current_ratio")) or 99) < 1:
        negative.append(f"{latest_label} 流動比 {_num(latest.get('current_ratio'), 2)}")
    pe_percentile = _finite((valuation.get("pe") or {}).get("percentile"))
    pbr_percentile = _finite((valuation.get("pbr") or {}).get("percentile"))
    if pe_percentile is not None:
        position.append(f"PER 位於近 3 年 {_pct(pe_percentile, 0)} 百分位（位置描述，不是便宜或貴的結論）")
    if pbr_percentile is not None:
        position.append(f"PBR 位於近 3 年 {_pct(pbr_percentile, 0)} 百分位（位置描述）")
    range_position = _finite((context.get("range_52w") or {}).get("position"))
    if range_position is not None and range_position < 0.3:
        position.append(f"股價位於 52 週區間下緣（位置 {_pct(range_position, 0)}）")
    if (_finite(flow.get("ratio")) or 0) < 0:
        risk.append(f"近 20 日法人合計占成交量 {_pct(flow.get('ratio'), 1, True)}（淨賣超）")
    risk_profile = financial.get("risk") or {}
    if (_finite(risk_profile.get("beta_vs_taiex")) or 0) > 1.2:
        risk.append(f"Beta（近 252 交易日）{_num(risk_profile.get('beta_vs_taiex'), 2)}")
    if (_finite(risk_profile.get("annualized_volatility")) or 0) > 0.4:
        risk.append(f"年化波動度（近 252 交易日）{_pct(risk_profile.get('annualized_volatility'), 1)}")
    if range_position is not None and range_position > 0.9:
        risk.append(f"股價位於 52 週區間上緣（位置 {_pct(range_position, 0)}）")
    if len(revenue) >= 24:
        yoy_values = [_finite(row.get("yoy")) for row in revenue[-12:]]
        clean = [value for value in yoy_values if value is not None]
        if len(clean) >= 6 and float(np.std(clean)) > 0.3:
            risk.append("近 12 月營收年增率波動較大")
    return {
        "正向觀察（非優勢）": positive[:5],
        "負向觀察（非弱勢）": negative[:5],
        "估值與價格位置（非機會）": position[:5],
        "風險觀察（非威脅）": risk[:5],
    }


def _long_term_paragraph(bundle: _Bundle) -> str:
    financial = bundle.financial or {}
    latest = financial.get("latest") or {}
    ttm = financial.get("ttm") or {}
    revenue = _revenue_records(bundle)
    parts: list[str] = []
    if len(revenue) >= 24:
        current = sum(_finite(row.get("revenue")) or 0 for row in revenue[-12:])
        previous = sum(_finite(row.get("revenue")) or 0 for row in revenue[-24:-12])
        if previous:
            parts.append(f"近 12 個月營收合計較前 12 個月 {_pct(current / previous - 1, 1, True)}")
    if len(revenue) >= 48:
        current = sum(_finite(row.get("revenue")) or 0 for row in revenue[-12:])
        base = sum(_finite(row.get("revenue")) or 0 for row in revenue[-48:-36])
        if base > 0 and current > 0:
            parts.append(f"近 3 年營收年複合成長率 {_pct((current / base) ** (1 / 3) - 1, 1, True)}")
    roe_ttm = ttm.get("roe_ttm")
    if _finite(roe_ttm) is None:
        roe_ttm = latest.get("roe")
    if _finite(roe_ttm) is not None:
        parts.append(f"{_date_text(latest.get('date'))} ROE TTM {_pct(roe_ttm, 1)}")
    if _finite(latest.get("debt_ratio")) is not None:
        parts.append(f"{_date_text(latest.get('date'))} 負債比 {_pct(latest.get('debt_ratio'), 1)}")
    if not parts:
        return "目前可得的歷史資料不足以形成長期趨勢描述；請補齊營收與財報後再閱讀此節。"
    return "以可得歷史資料觀察：" + "；".join(parts) + "。上述僅為歷史描述，不是未來預測。"


# ---------------------------------------------------------------------------
# 策略排名


_STRATEGY_CACHE: dict[str, list[dict[str, Any]]] = {}


def _strategy_ranking(bundle: _Bundle) -> list[dict[str, Any]]:
    specs = [spec for spec in strategy_specs() if spec.enabled]
    if not specs:
        return []
    signature = "|".join(
        f"{spec.key}:{','.join(f'{key}={value}' for key, value in sorted(spec.params.items()))}" for spec in specs
    )
    latest = str(pd.to_datetime(bundle.data["prices"]["date"]).max())
    key = f"{signature}@{latest}"
    if key in _STRATEGY_CACHE:
        return _STRATEGY_CACHE[key]
    pilot_path = PROJECT_ROOT / "config" / "pilot_universe.csv"
    if not pilot_path.is_file():
        return []
    pilot = pd.read_csv(pilot_path, dtype={"stock_id": "string"})
    prices = bundle.data["prices"].copy()
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices.loc[(prices["date"] >= pd.Timestamp("2013-01-01")) & (prices["date"] < pd.Timestamp("2025-01-01"))]
    benchmark = bundle.data["benchmark"].copy()
    benchmark["date"] = pd.to_datetime(benchmark["date"])
    rows: list[dict[str, Any]] = []
    for spec in specs:
        try:
            result = strategy_regime_table(bundle.cfg, spec.key, prices, pilot, benchmark)
        except (ValueError, KeyError):
            logger.warning("strategy regime unavailable for %s", spec.key, exc_info=True)
            continue
        overall = result.get("overall") or {}
        rows.append(
            {
                "key": spec.key,
                "label": spec.label,
                "category": spec.category,
                "description": spec.description,
                "overall": overall,
                "grade": grade_sharpe(_finite(overall.get("sharpe"))),
            }
        )
    rows.sort(key=lambda item: _finite((item.get("overall") or {}).get("sharpe")) or float("-inf"), reverse=True)
    _STRATEGY_CACHE[key] = rows
    return rows
