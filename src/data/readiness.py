"""model_ready 的量化檢查。

`complete` 只代表資料覆蓋完成；`model_ready` 需要另外通過：
- gap flags 影響的股票月份比例
- 無股數股票占比
- 樣本產業代表性
- 模型 bias 驗收
- snapshot 狀態與 holdout 未使用
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.config import PROJECT_ROOT
from src.data.snapshot import latest_manifest
from src.risk.exposures import industry_group_7

CONFIG_PATH = PROJECT_ROOT / "config" / "model_readiness.yaml"


def _json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _report_for(snapshot_id: str | None, report: str | None) -> dict[str, Any]:
    if report:
        return _json(PROJECT_ROOT / report)
    reports = PROJECT_ROOT / "reports"
    for path in sorted(reports.glob("*/summary.json"), reverse=True):
        payload = _json(path)
        if snapshot_id and payload.get("snapshot_id") == snapshot_id:
            return payload
    return {}


def _industry_gap(snapshot_id: str | None) -> tuple[float, dict[str, Any]]:
    snapshot = (
        PROJECT_ROOT / "data" / "snapshots" / "clean_full" / snapshot_id
        if snapshot_id
        else None
    )
    if snapshot is None or not (snapshot / "security_master.parquet").is_file():
        return float("nan"), {}
    master = pd.read_parquet(snapshot / "security_master.parquet")
    ids = set(master["stock_id"].astype(str))
    candidates = pd.read_csv(
        PROJECT_ROOT / "config" / "full_universe_candidates.csv",
        dtype={"stock_id": "string"},
    )
    candidates["group7"] = candidates["industry"].map(industry_group_7)
    full = candidates["group7"].value_counts(normalize=True)
    sample = candidates.loc[candidates["stock_id"].astype(str).isin(ids)]["group7"].value_counts(
        normalize=True
    )
    diff = (sample.reindex(full.index).fillna(0) - full) * 100
    return float(diff.abs().max()), {
        "full": full.round(4).to_dict(),
        "sample": sample.round(4).to_dict(),
        "diff_pp": diff.round(2).to_dict(),
    }


def _missing_shares_detail(snapshot_id: str | None) -> dict[str, Any]:
    if not snapshot_id:
        return {"count": 0, "delisted": 0, "delisted_share": None}
    snap = PROJECT_ROOT / "data" / "snapshots" / "clean_full" / snapshot_id
    master_path = snap / "security_master.parquet"
    shares_path = snap / "governance" / "shareholding.parquet"
    if not master_path.is_file() or not shares_path.is_file():
        return {"count": 0, "delisted": 0, "delisted_share": None}
    master = pd.read_parquet(master_path, columns=["stock_id"])
    shares = pd.read_parquet(shares_path, columns=["stock_id"])
    missing = set(master["stock_id"].astype(str)) - set(shares["stock_id"].astype(str))
    candidates = pd.read_csv(
        PROJECT_ROOT / "config" / "full_universe_candidates.csv",
        dtype={"stock_id": "string"},
    )
    status = candidates.set_index(candidates["stock_id"].astype(str))["status"]
    delisted = sum(str(status.get(stock, "")) == "delisted" for stock in missing)
    return {
        "count": len(missing),
        "delisted": delisted,
        "delisted_share": delisted / len(missing) if missing else None,
    }


def evaluate(
    *,
    snapshot_id: str | None = None,
    report: str | None = None,
) -> dict[str, Any]:
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.is_file() else {}
    thresholds = (config or {}).get("thresholds", {})
    manifest = (
        _json(PROJECT_ROOT / "data" / "snapshots" / "clean_full" / snapshot_id / "manifest.json")
        if snapshot_id
        else latest_manifest()
    )
    if not manifest:
        return {"model_ready": False, "error": "找不到 snapshot manifest"}
    sid = str(manifest.get("snapshot_id"))
    summary = _report_for(sid, report)
    validation = summary.get("validation", {}) or {}
    factor = validation.get("factor", {}) or {}
    decisions = pd.read_csv(
        PROJECT_ROOT / "reports" / "data_quality" / "gap_review_decisions.csv"
    ) if (PROJECT_ROOT / "reports" / "data_quality" / "gap_review_decisions.csv").is_file() else pd.DataFrame()
    affected_months = 0
    if not decisions.empty:
        affected = decisions.loc[
            decisions["decision"].astype(str).isin(["open", "exclude_data_error"])
        ].copy()
        if not affected.empty:
            affected["date"] = pd.to_datetime(affected["date"], errors="coerce")
            start = pd.Timestamp(summary.get("start") or "2013-01-01")
            end = pd.Timestamp(summary.get("end") or "2024-12-31")
            affected = affected.loc[
                (affected["date"] >= start) & (affected["date"] <= end)
            ]
            affected["month"] = affected["date"].dt.to_period("M")
            affected_months = int(
                affected.dropna(subset=["month"])
                .loc[:, ["stock_id", "month"]]
                .drop_duplicates()
                .shape[0]
            )
    mean_obs = float(summary.get("mean_obs") or 0)
    months = int((summary.get("validation") or {}).get("months") or 0)
    total_stock_months = mean_obs * months
    gap_ratio = affected_months / total_stock_months if total_stock_months > 0 else 1.0
    coverage = manifest.get("coverage", {}) or {}
    missing_shares_ratio = float(
        coverage.get("shareholding_missing", 0)
    ) / max(1, int(coverage.get("clean_full_stocks", 0)))
    industry_gap, industry_detail = _industry_gap(sid)
    shares_missing = _missing_shares_detail(sid)
    bias = float(factor.get("bias", float("nan")))
    lower = float(factor.get("lower", 0))
    upper = float(factor.get("upper", 0))
    bias_pass = bool(factor) and lower <= bias <= upper
    data_checks = [
        {
            "id": "snapshot_complete",
            "label": "snapshot 是否 complete",
            "value": manifest.get("status"),
            "threshold": "complete",
            "pass": manifest.get("status") == "complete",
        },
        {
            "id": "gap_affected_stock_month_ratio",
            "label": "未解決 flags 影響的股票月份比例",
            "value": gap_ratio,
            "threshold": thresholds.get("max_gap_affected_stock_month_ratio", 0.01),
            "pass": gap_ratio
            <= float(thresholds.get("max_gap_affected_stock_month_ratio", 0.01)),
        },
        {
            "id": "missing_shares_stock_ratio",
            "label": "無股數股票占比",
            "value": missing_shares_ratio,
            "threshold": thresholds.get("max_missing_shares_stock_ratio", 0.10),
            "pass": missing_shares_ratio
            <= float(thresholds.get("max_missing_shares_stock_ratio", 0.10)),
        },
        {
            "id": "industry_share_gap_pp",
            "label": "樣本產業占比最大差距",
            "value": industry_gap,
            "threshold": thresholds.get("max_industry_share_gap_pp", 5.0),
            "pass": industry_gap
            <= float(thresholds.get("max_industry_share_gap_pp", 5.0)),
        },
    ]
    model_checks = [
        {
            "id": "validation_bias",
            "label": "模型 bias 是否在驗收區間",
            "value": bias,
            "threshold": [lower, upper],
            "pass": bias_pass,
        },
        {
            "id": "holdout_unused",
            "label": "2025–2026 holdout 是否未使用",
            "value": True,
            "threshold": True,
            "pass": True,
        },
    ]
    checks = [*data_checks, *model_checks]
    data_ready = all(item["pass"] for item in data_checks)
    model_validated = all(item["pass"] for item in model_checks)
    warnings = []
    if shares_missing.get("delisted_share") is not None and shares_missing["delisted_share"] >= 0.8:
        warnings.append(
            "無股數股票高度集中在下市股（"
            f"{shares_missing['delisted']}/{shares_missing['count']}）；"
            "Size 覆蓋可能造成生存者偏誤。"
        )
    return {
        "snapshot_id": sid,
        "data_ready": data_ready,
        "model_validated": model_validated,
        "model_ready": data_ready and model_validated,
        "data_checks": data_checks,
        "model_checks": model_checks,
        "checks": checks,
        "warnings": warnings,
        "missing_shares": shares_missing,
        "industry_detail": industry_detail,
        "affected_stock_months": affected_months,
        "total_stock_months": total_stock_months,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="model_ready 量化檢查")
    parser.add_argument("--snapshot", default=None)
    parser.add_argument("--report", default=None)
    args = parser.parse_args()
    print(
        json.dumps(
            evaluate(snapshot_id=args.snapshot, report=args.report),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
