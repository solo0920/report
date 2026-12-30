"""Tier 1 demo bundle：從已凍結研究版本投影出可公開的衍生結果。

使用方式：
    uv run python -m src.report.demo_bundle --version pilot_v1_method
    uv run python -m src.report.demo_bundle --version pilot_v1_method --force

輸出：`reports/demo/<version>/`，只含衍生統計、宇宙摘要、少量個案與報告。
原始價格、成交量、營收金額、法人張數、進出場價格與個股×月份面板一律不寫入。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.config import PROJECT_ROOT, Config, load_config
from src.report import versions

UNIVERSE_FIELDS = (
    "stock_id",
    "name",
    "industry",
    "market",
    "group",
    "selection_reason",
    "selected_as_of",
    "listing_date",
    "delisting_date",
    "delisting_date_approx",
    "revenue_months",
    "flow_days",
    "surp_events",
    "avg_surp",
    "q5_months",
    "q5_contribution",
    "q5_contribution_share",
)
MONTHLY_FIELDS = (
    "revenue_month",
    "long_short_net_50",
    "q5_net",
    "benchmark_return",
    "universe_net",
    "q5_excess_taiex_net",
)


def load_demo_config() -> dict[str, Any]:
    """讀取 config/demo.yaml 的 demo 區段。"""
    path = PROJECT_ROOT / "config" / "demo.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    demo = payload.get("demo", payload)
    if not isinstance(demo, dict):
        raise ValueError("config/demo.yaml 格式錯誤")
    return demo


def load_policy(name: str, key: str) -> Any:
    """讀取 demo policy YAML。"""
    path = PROJECT_ROOT / "config" / name
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return payload.get(key, [])


def sha256(path: Path) -> str:
    """計算檔案 SHA-256。"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_bundle(
    cfg: Config,
    version: str | None = None,
    *,
    force: bool = False,
    output_root: Path | None = None,
) -> dict[str, Any]:
    """建立 Tier 1 demo bundle，回傳 manifest。"""
    demo_cfg = load_demo_config()
    target = str(version or demo_cfg.get("bundle_version", "pilot_v1_method"))
    if not versions.is_frozen(cfg, target):
        raise versions.VersionError(f"{target} 尚未凍結；Demo 只服務已凍結版本")
    source = versions.version_dir(cfg, target, must_exist=True)
    bundle_root = (
        output_root
        if output_root is not None
        else PROJECT_ROOT / str(demo_cfg.get("bundle_root", "reports/demo"))
    )
    output = bundle_root / target
    if output.exists():
        if not force:
            raise FileExistsError(f"{output} 已存在；使用 --force 重建")
        shutil.rmtree(output)
    output.mkdir(parents=True, exist_ok=True)

    summary = json.loads((source / "research_summary.json").read_text(encoding="utf-8"))
    universe = pd.read_csv(
        source / "tables" / "universe_stats.csv",
        dtype={"stock_id": "string", "selected_as_of": "string"},
    )
    monthly = pd.read_csv(source / "tables" / "monthly_portfolios.csv")
    case_codes = [str(code) for code in demo_cfg.get("case_codes", [])][
        : int(demo_cfg.get("max_cases", 4))
    ]
    cases = _case_payload(summary, monthly, case_codes)
    meta = {
        "version": target,
        "tier": "Tier 1",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source_generated_at": summary.get("generated_at"),
        "data_as_of": (summary.get("pilot") or {}).get("data_end"),
        "sample_start": str(cfg.get("sample.in_sample_start", "2013-01-01")),
        "sample_end": str(cfg.get("sample.out_sample_end", "2024-12-31")),
        "data_source": (summary.get("pilot") or {}).get("data_source", "FinMind"),
        "attribution": "資料來源：FinMind（原始來源含臺灣證券交易所等）；衍生結果。",
        "license": "僅供研究與參考，非投資建議；不重製原始序列。",
        "universe": (summary.get("pilot") or {}).get("universe"),
        "holding": (summary.get("pilot") or {}).get("holding_label"),
        "benchmark": (summary.get("pilot") or {}).get("benchmark"),
        "disclaimer": "本 Demo 只呈現處理後的研究衍生結果，不構成投資建議。",
    }
    payloads: dict[str, Any] = {
        "meta": meta,
        "headline": summary.get("headline", {}),
        "pilot": summary.get("pilot", {}),
        "performance": summary.get("performance", {}),
        "quintiles": summary.get("quintiles", []),
        "ic": summary.get("ic", {}),
        "environments": summary.get("environments", []),
        "robustness": summary.get("robustness", []),
        "multiple_testing": summary.get("multiple_testing", []),
        "capacity": summary.get("capacity", []),
        "concentration": _sanitize_concentration(summary.get("concentration", {})),
        "comparison": summary.get("comparison"),
        "cases": cases,
        "universe": _universe_payload(universe),
        "monthly_series": _monthly_payload(monthly),
        "caveats": summary.get("caveats", []),
    }
    fields = set(str(item) for item in load_policy("demo_forbidden_fields.yaml", "fields"))
    terms = [str(item) for item in load_policy("forbidden_terms.yaml", "terms")]
    _validate_object(payloads, "bundle", fields, terms)

    for name, payload in payloads.items():
        (output / f"{name}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
    report = _render_report(payloads)
    _validate_object(report, "report", fields, terms)
    (output / "demo_report.md").write_text(report, encoding="utf-8")

    if demo_cfg.get("stock_cards", True):
        from src.report.demo_one_pager import write_bundle as write_stock_card

        cards: list[dict[str, Any]] = []
        for code in case_codes:
            card_dir = output / "stock_cards" / code
            card_manifest = write_stock_card(code, target, card_dir, as_of="2024-12-31")
            cards.append(
                {
                    "stock_id": code,
                    "as_of": card_manifest.get("as_of"),
                    "json": f"stock_cards/{code}/demo_card.json",
                    "pdf": f"stock_cards/{code}/demo_card.pdf",
                }
            )
        card_payload = {"version": target, "items": cards}
        _validate_object(card_payload, "stock_cards", fields, terms)
        (output / "stock_cards.json").write_text(
            json.dumps(card_payload, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )

    files = {
        str(path.relative_to(output)): sha256(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != "MANIFEST.json"
    }
    manifest = {
        "version": target,
        "tier": "Tier 1",
        "generated_at": meta["generated_at"],
        "data_as_of": meta["data_as_of"],
        "files": files,
        "n_files": len(files),
    }
    (output / "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest


def verify_bundle(path: Path) -> dict[str, Any]:
    """驗證 demo bundle 的 manifest 與所有檔案雜湊。"""
    manifest_path = path / "MANIFEST.json"
    if not manifest_path.is_file():
        raise ValueError("Demo bundle 缺少 MANIFEST.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files", {})
    if not isinstance(files, dict) or not files:
        raise ValueError("Demo manifest 沒有檔案清單")
    for relative, expected in files.items():
        file_path = (path / relative).resolve()
        if path.resolve() not in file_path.parents:
            raise ValueError(f"Demo manifest 路徑跳脫：{relative}")
        if not file_path.is_file():
            raise ValueError(f"Demo bundle 缺少檔案：{relative}")
        if sha256(file_path) != expected:
            raise ValueError(f"Demo bundle 雜湊不符：{relative}")
    return manifest


def _universe_payload(frame: pd.DataFrame) -> list[dict[str, Any]]:
    columns = [column for column in UNIVERSE_FIELDS if column in frame.columns]
    subset = frame.loc[:, columns].copy()
    for column in ("selected_as_of", "listing_date", "delisting_date"):
        if column in subset.columns:
            subset[column] = subset[column].astype("string")
    return json.loads(subset.to_json(orient="records", force_ascii=False))


def _monthly_payload(frame: pd.DataFrame) -> list[dict[str, Any]]:
    columns = [column for column in MONTHLY_FIELDS if column in frame.columns]
    subset = frame.loc[:, columns].copy()
    subset["revenue_month"] = pd.to_datetime(subset["revenue_month"]).dt.strftime("%Y-%m-%d")
    return json.loads(subset.to_json(orient="records", force_ascii=False))


def _case_payload(
    summary: dict[str, Any], monthly: pd.DataFrame, case_codes: list[str]
) -> list[dict[str, Any]]:
    if not case_codes:
        return []
    benchmark = (
        monthly.assign(revenue_month=pd.to_datetime(monthly["revenue_month"]))
        .set_index("revenue_month")["benchmark_return"]
        .to_dict()
    )
    cases: list[dict[str, Any]] = []
    for case in summary.get("cases", []):
        if str(case.get("stock_id")) not in case_codes:
            continue
        month = pd.Timestamp(case["revenue_month"]).normalize()
        bench = benchmark.get(month)
        gross = case.get("gross_return")
        excess = (
            float(gross) - float(bench)
            if gross is not None and bench is not None and pd.notna(bench)
            else None
        )
        cases.append(
            {
                "stock_id": str(case.get("stock_id")),
                "name": case.get("name"),
                "revenue_month": str(case.get("revenue_month")),
                "entry_date": str(case.get("entry_date")),
                "exit_date": str(case.get("exit_date")),
                "winner": bool(case.get("winner")),
                "surp": case.get("surp"),
                "yoy": case.get("yoy"),
                "expected_yoy": case.get("expected_yoy"),
                "event_excess_vs_taiex": excess,
                "note": "只呈現事件期相對 TAIEX 的衍生超額，不含個股價格或報酬。",
            }
        )
    return cases


def _sanitize_concentration(payload: dict[str, Any]) -> dict[str, Any]:
    """將集中度 records 的 contribution 改名，避免與個股×月份面板欄位混淆。"""
    if not payload:
        return {}
    out = dict(payload)
    out["top_stocks"] = [
        {**row, "q5_contribution": row.get("contribution")}
        for row in payload.get("top_stocks", [])
    ]
    for row in out["top_stocks"]:
        row.pop("contribution", None)
    out["top_industries"] = [
        {**row, "industry_contribution": row.get("contribution")}
        for row in payload.get("top_industries", [])
    ]
    for row in out["top_industries"]:
        row.pop("contribution", None)
    return out


def _render_report(payloads: dict[str, Any]) -> str:
    meta = payloads["meta"]
    headline = payloads["headline"]
    pilot = payloads["pilot"]
    comparison = payloads.get("comparison") or {}
    robustness = payloads.get("robustness", [])
    multiple = payloads.get("multiple_testing", [])
    concentration = payloads.get("concentration") or {}
    cases = payloads.get("cases", [])
    lines = [
        f"# 量化智研 Quant Intelligence — Demo（{meta['version']}）",
        "",
        "> Tier 1：只呈現研究衍生結果，不含原始價格、成交量、營收金額、法人張數或個股×月份面板。",
        "",
        "## 研究設定",
        "",
        f"- 宇宙：{pilot.get('universe', '—')} 檔（{pilot.get('current', '—')} 現行 + "
        f"{pilot.get('delisted', '—')} 下市），固定 pilot 樣本。",
        f"- 期間：{meta.get('sample_start', '—')} 至 {meta.get('sample_end', '—')}。",
        f"- 進場：{pilot.get('entry_rule', '—')}；{pilot.get('holding_label', '—')}。",
        f"- 基準：{pilot.get('benchmark', '—')}。",
        f"- 資料源：{meta.get('data_source', '—')}。",
        "",
        "## 核心結果",
        "",
        "| 指標 | 數值 |",
        "|---|---:|",
        f"| 多空 50/50 淨年化 | {_pct(headline.get('long_short_net_ann'))} |",
        f"| 多空 50/50 Sharpe | {_num(headline.get('long_short_sharpe'))} |",
        f"| Q5 純多淨年化 | {_pct(headline.get('q5_net_ann'))} |",
        f"| Q5 超額 vs TAIEX | {_pct(headline.get('q5_excess_taiex_ann'))} |",
        f"| Q5 alpha vs TAIEX | {_pct(headline.get('q5_alpha_ann'))}"
        f"（t {_num(headline.get('q5_alpha_t'))}） |",
        f"| TAIEX 報酬指數年化 | {_pct(headline.get('benchmark_ann'))} |",
        "",
        "Q5 的報酬大部分可由市場 beta 解釋；對 TAIEX 的 alpha 接近零。",
        "",
    ]
    if comparison:
        lines += [
            "## 與 Pilot v0 比較",
            "",
            "| 指標 | pilot_v0 | " + str(comparison["current"]["version"]) + " |",
            "|---|---:|---:|",
            f"| 多空淨年化 | {_pct(comparison['previous'].get('long_short_net_ann'))} | "
            f"{_pct(comparison['current'].get('long_short_net_ann'))} |",
            f"| Q5 淨年化 | {_pct(comparison['previous'].get('q5_net_ann'))} | "
            f"{_pct(comparison['current'].get('q5_net_ann'))} |",
            f"| Q5 alpha vs TAIEX | — | "
            f"{_pct(comparison['current'].get('q5_alpha_ann'))} |",
            "",
        ]
    lines += [
        "## 穩健性",
        "",
        "| 版本 | 狀態 | 年化 | 備註 |",
        "|---|---|---:|---|",
    ]
    for row in robustness:
        lines.append(
            f"| {row.get('version')} | {row.get('status')} | "
            f"{_pct(row.get('ann_return'))} | {row.get('note') or '—'} |"
        )
    lines += [
        "",
        "## 多重檢定",
        "",
        "| 家族 | 檢定 | t | Holm p | BH p |",
        "|---|---|---:|---:|---:|",
    ]
    for row in multiple:
        lines.append(
            f"| {row.get('family')} | {row.get('test')} | {_num(row.get('t_stat'))} | "
            f"{_plain(row.get('holm_p'), 3)} | {_plain(row.get('bh_p'), 3)} |"
        )
    lines += [
        "",
        "## Q5 集中度",
        "",
        f"- 前 5 大個股占正貢獻：{_pct(concentration.get('top5_positive_share'), signed=False)}",
        f"- 絕對貢獻 HHI：{_plain(concentration.get('hhi_abs'), 3)}",
        f"- 月內最大個股絕對貢獻占比平均："
        f"{_pct(concentration.get('avg_max_stock_share'), signed=False)}",
        "",
        "## 個案（只列衍生超額）",
        "",
        "| 股票 | 月份 | 結果 | 事件期相對 TAIEX |",
        "|---|---|---|---:|",
    ]
    for case in cases:
        lines.append(
            f"| {case['stock_id']} {case.get('name') or ''} | {case['revenue_month']} | "
            f"{'正向' if case.get('winner') else '負向'} | "
            f"{_pct(case.get('event_excess_vs_taiex'))} |"
        )
    lines += [
        "",
        "## 限制",
        "",
        "- 固定 97 檔 TWSE pilot 宇宙，不是完整上市櫃宇宙。",
        "- 無逐檔實際公告日，採次月 11 日保守進場；R5 標 N/A。",
        "- 組合 open-to-open、TAIEX 基準 close-to-close，存在少許日內 alignment 差異。",
        "- Demo 只讀已凍結 bundle；不含原始序列、下載或即時生成。",
        "",
        f"> {meta.get('attribution', '')}　{meta.get('disclaimer', '')}",
        "",
    ]
    return "\n".join(lines)


def _validate_object(value: Any, path: str, fields: set[str], terms: list[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key) in fields:
                raise ValueError(f"Demo 含禁用欄位：{path}.{key}")
            _validate_object(item, f"{path}.{key}", fields, terms)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _validate_object(item, f"{path}[{index}]", fields, terms)
    elif isinstance(value, str):
        for term in terms:
            if term in value:
                raise ValueError(f"Demo 含禁用詞：{term}（{path}）")


def _pct(value: Any, *, signed: bool = True) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    text = f"{number * 100:+.1f}%" if signed else f"{number * 100:.1f}%"
    return text


def _num(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value):+.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def _plain(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def main() -> None:
    """CLI 入口。"""
    parser = argparse.ArgumentParser(description="建立 Tier 1 demo bundle")
    parser.add_argument("--version", default=None, help="已凍結的結果版本")
    parser.add_argument("--force", action="store_true", help="覆寫既有 demo bundle")
    args = parser.parse_args()
    cfg = load_config()
    manifest = build_bundle(cfg, args.version, force=args.force)
    print(
        f"已建立 demo bundle：{manifest['version']}（{manifest['n_files']} 個檔案）"
    )


if __name__ == "__main__":
    main()
