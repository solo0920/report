"""BI 星型模型匯出。

把研究資料整理成 Power BI 可直接載入的維度表與事實表（CSV），
輸出 `reports/bi_export/` 與 `manifest.json`（schema、主鍵、列數、checksum、品質檢查）。

輸入時點：執行當下讀取 `data/clean`、`data/features`、`config` 與 `reports`。
輸出時點：寫出指定期間（預設 2013–2024 研究樣本）的 CSV 與 manifest。
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.config import PROJECT_ROOT

EXPORT_VERSION = "1.0"
DEFAULT_EXPORT_DIR = PROJECT_ROOT / "reports" / "bi_export"


def _sample_period() -> tuple[str, str]:
    """讀取 config/main.yaml 的樣本期間；缺少設定時回退 2013–2024。"""
    start, end = "2013-01-01", "2024-12-31"
    path = PROJECT_ROOT / "config" / "main.yaml"
    if not path.is_file():
        return start, end
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        sample = cfg.get("sample") or {}
        start = str(sample.get("in_sample_start") or start)
        end = str(sample.get("out_sample_end") or end)
    except (OSError, yaml.YAMLError):
        pass
    return start, end


def _read_csv(path: Path, **kwargs: Any) -> pd.DataFrame:
    if not path.is_file():
        return pd.DataFrame()
    return pd.read_csv(path, **kwargs)


def _read_parquet(path: Path) -> pd.DataFrame:
    if not path.is_file():
        return pd.DataFrame()
    return pd.read_parquet(path)


def _clean_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """把日期轉 ISO 字串、數值 NaN 保持空白，方便 CSV 匯入 Power BI。"""
    out = frame.copy()
    for column in out.columns:
        series = out[column]
        if pd.api.types.is_datetime64_any_dtype(series):
            out[column] = series.dt.strftime("%Y-%m-%d")
        elif series.dtype == "object":
            out[column] = series.map(
                lambda value: value.strftime("%Y-%m-%d")
                if isinstance(value, (pd.Timestamp, datetime))
                else value
            )
    return out


def _write_csv(frame: pd.DataFrame, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = _clean_frame(frame)
    clean.to_csv(path, index=False, encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


def _dim_security() -> pd.DataFrame:
    universe = _read_csv(
        PROJECT_ROOT / "config" / "pilot_universe.csv",
        dtype={"stock_id": str},
    )
    master = _read_parquet(PROJECT_ROOT / "data" / "clean" / "security_master.parquet")
    if master.empty:
        base = universe.copy()
        base["listing_date"] = None
        base["delisting_date"] = None
    else:
        master = master.copy()
        master["stock_id"] = master["stock_id"].astype(str)
        keep = ["stock_id", "listing_date", "delisting_date"]
        base = universe.merge(master[keep], on="stock_id", how="left", suffixes=("", "_master"))
        # pilot_universe 的 name／market 為主要顯示欄位；master 補上市櫃日期。
    if "group" in base.columns:
        base["is_current"] = base["group"].astype(str).eq("current")
    base["is_pilot"] = True
    columns = [
        column
        for column in [
            "stock_id",
            "name",
            "industry",
            "market",
            "group",
            "selection_reason",
            "selected_as_of",
            "listing_date",
            "delisting_date",
            "is_current",
            "is_pilot",
        ]
        if column in base.columns
    ]
    return base[columns].sort_values("stock_id").reset_index(drop=True)


def _dim_date(start: str, end: str) -> pd.DataFrame:
    dates = pd.date_range(start=start, end=end, freq="D")
    frame = pd.DataFrame({"date_key": dates.strftime("%Y-%m-%d")})
    frame["year"] = dates.year
    frame["quarter"] = dates.quarter
    frame["month"] = dates.month
    frame["year_month"] = dates.strftime("%Y-%m")
    frame["month_name"] = dates.month.map(lambda value: f"{value:02d}月")
    frame["is_month_end"] = dates.is_month_end
    return frame


def _dim_factor() -> pd.DataFrame:
    names: list[str] = []
    path = PROJECT_ROOT / "config" / "models.yaml"
    if path.is_file():
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            for model in raw.get("models") or []:
                if isinstance(model, dict) and model.get("id") == "reduced_barra_v1":
                    names = [str(item) for item in (model.get("factors") or [])]
                    break
        except (OSError, yaml.YAMLError):
            names = []
    summary_path = PROJECT_ROOT / "reports" / "risk_v1" / "summary.json"
    risk_names: list[str] = []
    if summary_path.is_file():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            risk_names = [str(item) for item in (summary.get("factor_names") or [])]
        except (OSError, json.JSONDecodeError):
            risk_names = []
    ordered: list[tuple[str, str]] = []
    seen: set[str] = set()
    for name in risk_names:
        if name not in seen:
            ordered.append((name, "industry" if name.startswith("ind_") else "style"))
            seen.add(name)
    for name in names:
        if name.startswith("industry_"):
            # config/models.yaml 的 industry_7／industry_12 是分組占位，不是實際因子欄位。
            continue
        if name not in seen:
            ordered.append((name, "style"))
            seen.add(name)
    display = {
        "market": "市場",
        "beta": "Beta",
        "momentum": "動能",
        "resid_vol": "殘差波動",
        "liquidity": "流動性",
        "value": "價值",
        "size": "規模",
    }
    return pd.DataFrame(
        [
            {
                "factor_name": name,
                "category": category,
                "display_name": display.get(name, name.replace("ind_", "產業：")),
            }
            for name, category in ordered
        ]
    )


def _fact_monthly_revenue(start: str, end: str) -> pd.DataFrame:
    frame = _read_parquet(PROJECT_ROOT / "data" / "clean" / "monthly_revenue.parquet")
    if frame.empty:
        return pd.DataFrame()
    frame = frame.copy()
    frame["stock_id"] = frame["stock_id"].astype(str)
    frame["revenue_month"] = pd.to_datetime(frame["revenue_month"])
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
    frame = frame[(frame["revenue_month"] >= start_ts) & (frame["revenue_month"] <= end_ts)]
    frame["year_month"] = frame["revenue_month"].dt.strftime("%Y-%m")
    frame = frame.rename(columns={"revenue_month": "revenue_date"})
    frame["revenue_date"] = frame["revenue_date"].dt.strftime("%Y-%m-%d")
    columns = [c for c in ["stock_id", "revenue_date", "year_month", "revenue", "announce_date"] if c in frame.columns]
    return frame[columns].sort_values(["stock_id", "revenue_date"]).reset_index(drop=True)


def _fact_surp_events(start: str, end: str) -> pd.DataFrame:
    frame = _read_parquet(PROJECT_ROOT / "data" / "features" / "events.parquet")
    if frame.empty:
        return pd.DataFrame()
    frame = frame.copy()
    frame["stock_id"] = frame["stock_id"].astype(str)
    if "surp" in frame.columns:
        frame = frame[frame["surp"].notna()]
    if "signal_date" in frame.columns:
        dates = pd.to_datetime(frame["signal_date"])
        mask = (dates >= pd.Timestamp(start)) & (dates <= pd.Timestamp(end))
        frame = frame[mask]
    keep = [
        "stock_id",
        "revenue_month",
        "signal_date",
        "entry_date",
        "yoy",
        "expected_yoy",
        "sigma_yoy",
        "surp",
        "foreign_pre20",
        "foreign_pre5",
        "foreign_post1",
        "trust_pre20",
        "trust_pre5",
        "trust_post1",
        "adv60_twd",
        "reversal_1m",
        "momentum_12_1",
        "pbr",
        "book_to_price",
        "date_source",
    ]
    columns = [c for c in keep if c in frame.columns]
    out = frame[columns].copy()
    for column in ("revenue_month", "signal_date", "entry_date"):
        if column in out.columns:
            out[column] = pd.to_datetime(out[column]).dt.strftime("%Y-%m-%d")
    return out.sort_values(["stock_id", "signal_date"]).reset_index(drop=True)


def _fact_institutional_monthly(start: str, end: str) -> pd.DataFrame:
    frame = _read_parquet(PROJECT_ROOT / "data" / "clean" / "institutional_flows.parquet")
    if frame.empty:
        return pd.DataFrame()
    frame = frame.copy()
    frame["stock_id"] = frame["stock_id"].astype(str)
    frame["date"] = pd.to_datetime(frame["date"])
    mask = (frame["date"] >= pd.Timestamp(start)) & (frame["date"] <= pd.Timestamp(end))
    frame = frame[mask]
    frame["year_month"] = frame["date"].dt.strftime("%Y-%m")
    grouped = (
        frame.groupby(["stock_id", "year_month"], as_index=False)
        .agg(
            foreign_net_shares=("foreign_net_shares", "sum"),
            trust_net_shares=("trust_net_shares", "sum"),
            trading_days=("date", "nunique"),
        )
        .sort_values(["stock_id", "year_month"])
        .reset_index(drop=True)
    )
    return grouped


def _fact_performance() -> pd.DataFrame:
    path = PROJECT_ROOT / "reports" / "pilot_v1_method" / "research_summary.json"
    if not path.is_file():
        return pd.DataFrame()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return pd.DataFrame()
    rows: list[dict[str, Any]] = []
    for portfolio, metrics in (payload.get("performance") or {}).items():
        if not isinstance(metrics, dict):
            continue
        for metric, value in metrics.items():
            if value is None:
                continue
            rows.append(
                {
                    "version": "pilot_v1_method",
                    "portfolio": portfolio,
                    "metric": metric,
                    "value": value,
                    "sample": "2013–2024",
                }
            )
    return pd.DataFrame(rows)


def _fact_risk_validation() -> pd.DataFrame:
    path = PROJECT_ROOT / "reports" / "risk_v1" / "summary.json"
    if not path.is_file():
        return pd.DataFrame()
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return pd.DataFrame()
    rows: list[dict[str, Any]] = []
    validation = summary.get("validation") or {}
    for model_name in ("factor", "factor_common", "ledoit_wolf", "historical", "factor_cap"):
        item = validation.get(model_name)
        if not isinstance(item, dict):
            continue
        bias = item.get("bias")
        lower = item.get("lower")
        upper = item.get("upper")
        passed = bool(
            bias is not None
            and lower is not None
            and upper is not None
            and float(lower) <= float(bias) <= float(upper)
        )
        rows.append(
            {
                "model": model_name,
                "bias": bias,
                "lower": lower,
                "upper": upper,
                "months": item.get("months"),
                "passed": passed,
            }
        )
    return pd.DataFrame(rows)


def _schema_rows(frame: pd.DataFrame) -> list[dict[str, str]]:
    return [{"name": str(column), "dtype": str(frame[column].dtype)} for column in frame.columns]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _quality_checks(tables: dict[str, pd.DataFrame], start: str, end: str) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []

    def add(table: str, check: str, passed: bool, detail: str) -> None:
        checks.append({"table": table, "check": check, "passed": bool(passed), "detail": detail})

    security = tables.get("dim_security")
    if security is not None and not security.empty:
        add(
            "dim_security",
            "primary_key_unique",
            not security["stock_id"].duplicated().any(),
            f"{security['stock_id'].nunique()} unique stock_id",
        )
        add("dim_security", "non_empty", len(security) > 0, f"{len(security)} rows")
    for name in ("fact_monthly_revenue", "fact_surp_events", "fact_institutional_monthly"):
        frame = tables.get(name)
        if frame is None:
            continue
        add(name, "non_empty", len(frame) > 0, f"{len(frame)} rows")
        if not frame.empty and "stock_id" in frame.columns and security is not None:
            missing = sorted(set(frame["stock_id"]) - set(security["stock_id"]))
            add(
                name,
                "stock_id_in_dim_security",
                not missing,
                "all stock_id resolve" if not missing else f"missing: {', '.join(missing[:5])}",
            )
    date_frame = tables.get("dim_date")
    if date_frame is not None and not date_frame.empty:
        add(
            "dim_date",
            "covers_sample_period",
            date_frame["date_key"].min() <= start and date_frame["date_key"].max() >= end,
            f"{date_frame['date_key'].min()} – {date_frame['date_key'].max()}",
        )
    return checks


TABLE_META: dict[str, dict[str, str]] = {
    "dim_security": {
        "description": "Pilot 宇宙個股維度表（代號、產業、上市櫃與入選原因）",
        "grain": "stock_id",
        "primary_key": "stock_id",
        "source": "config/pilot_universe.csv + data/clean/security_master.parquet",
    },
    "dim_date": {
        "description": "研究期間日曆維度表",
        "grain": "date_key (day)",
        "primary_key": "date_key",
        "source": "sample period in config/main.yaml",
    },
    "dim_factor": {
        "description": "風險模型因子維度表",
        "grain": "factor_name",
        "primary_key": "factor_name",
        "source": "config/models.yaml + reports/risk_v1/summary.json",
    },
    "fact_monthly_revenue": {
        "description": "月營收事實表（研究期間）",
        "grain": "stock_id × revenue_date (month)",
        "primary_key": "stock_id, revenue_date",
        "source": "data/clean/monthly_revenue.parquet",
    },
    "fact_surp_events": {
        "description": "SURP 事件與法人籌碼特徵事實表（研究期間）",
        "grain": "stock_id × signal_date (event)",
        "primary_key": "stock_id, signal_date",
        "source": "data/features/events.parquet",
    },
    "fact_institutional_monthly": {
        "description": "法人買賣超月彙總事實表（研究期間）",
        "grain": "stock_id × year_month",
        "primary_key": "stock_id, year_month",
        "source": "data/clean/institutional_flows.parquet",
    },
    "fact_performance": {
        "description": "Pilot 主版本組合績效指標（長表）",
        "grain": "portfolio × metric",
        "primary_key": "version, portfolio, metric",
        "source": "reports/pilot_v1_method/research_summary.json",
    },
    "fact_risk_validation": {
        "description": "Barra-style 風險模型驗收指標",
        "grain": "model",
        "primary_key": "model",
        "source": "reports/risk_v1/summary.json",
    },
}


def build_export(output_dir: Path | None = None, *, force: bool = True) -> dict[str, Any]:
    """建立 BI 匯出檔與 manifest；回傳 manifest 內容。"""
    target = Path(output_dir) if output_dir is not None else DEFAULT_EXPORT_DIR
    manifest_path = target / "manifest.json"
    if not force and manifest_path.is_file():
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    target.mkdir(parents=True, exist_ok=True)
    start, end = _sample_period()
    builders: dict[str, Any] = {
        "dim_security": lambda: _dim_security(),
        "dim_date": lambda: _dim_date(start, end),
        "dim_factor": lambda: _dim_factor(),
        "fact_monthly_revenue": lambda: _fact_monthly_revenue(start, end),
        "fact_surp_events": lambda: _fact_surp_events(start, end),
        "fact_institutional_monthly": lambda: _fact_institutional_monthly(start, end),
        "fact_performance": lambda: _fact_performance(),
        "fact_risk_validation": lambda: _fact_risk_validation(),
    }
    tables: dict[str, pd.DataFrame] = {}
    manifest_tables: dict[str, dict[str, Any]] = {}
    for name, builder in builders.items():
        frame = builder()
        if frame is None:
            frame = pd.DataFrame()
        frame = frame.reset_index(drop=True)
        path = target / f"{name}.csv"
        digest = _write_csv(frame, path)
        tables[name] = frame
        meta = TABLE_META.get(name, {})
        manifest_tables[name] = {
            "file": path.name,
            "row_count": int(len(frame)),
            "description": meta.get("description", ""),
            "grain": meta.get("grain", ""),
            "primary_key": meta.get("primary_key", ""),
            "source": meta.get("source", ""),
            "columns": _schema_rows(frame),
            "checksum_sha256": digest,
            "preview": _clean_frame(frame.head(5)).where(pd.notna(frame.head(5)), None).to_dict(orient="records"),
        }
    checks = _quality_checks(tables, start, end)
    manifest = {
        "contract_version": EXPORT_VERSION,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "period": {"start": start, "end": end},
        "star_schema": {
            "dimensions": [name for name in manifest_tables if name.startswith("dim_")],
            "facts": [name for name in manifest_tables if name.startswith("fact_")],
            "relationships": [
                {"from": "fact_monthly_revenue.stock_id", "to": "dim_security.stock_id"},
                {"from": "fact_surp_events.stock_id", "to": "dim_security.stock_id"},
                {"from": "fact_institutional_monthly.stock_id", "to": "dim_security.stock_id"},
            ],
        },
        "tables": manifest_tables,
        "checks": checks,
        "all_checks_passed": all(item["passed"] for item in checks),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def ensure_export() -> dict[str, Any]:
    """回傳現有 manifest；不存在時才建立。"""
    manifest_path = DEFAULT_EXPORT_DIR / "manifest.json"
    if manifest_path.is_file():
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    return build_export(force=True)


def table_path(name: str) -> Path:
    """取得白名單表名的 CSV 路徑。"""
    manifest = ensure_export()
    if name not in manifest.get("tables", {}):
        raise KeyError(name)
    return DEFAULT_EXPORT_DIR / manifest["tables"][name]["file"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="匯出 Power BI-ready 星型模型 CSV 與 manifest")
    parser.add_argument("--output-dir", type=Path, default=None, help="輸出目錄（預設 reports/bi_export）")
    parser.add_argument("--no-force", action="store_true", help="manifest 已存在時略過重建")
    args = parser.parse_args(argv)
    manifest = build_export(args.output_dir, force=not args.no_force)
    print(
        json.dumps(
            {
                "output_dir": str(args.output_dir or DEFAULT_EXPORT_DIR),
                "tables": {name: meta["row_count"] for name, meta in manifest["tables"].items()},
                "all_checks_passed": manifest["all_checks_passed"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
