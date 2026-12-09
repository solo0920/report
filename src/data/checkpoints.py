"""資料擴充檢查點：覆蓋率、樣本代表性與 checkpoint 報告。"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.config import PROJECT_ROOT
from src.data.readiness import evaluate
from src.risk.exposures import industry_group_7

CONFIG_PATH = PROJECT_ROOT / "config" / "checkpoints.yaml"
STATE_PATH = PROJECT_ROOT / ".run" / "checkpoints.json"


def _config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.is_file() else {}


def _count() -> int:
    path = PROJECT_ROOT / "data" / "clean_full" / "security_master.parquet"
    if not path.is_file():
        return 0
    return int(pd.read_parquet(path, columns=["stock_id"])["stock_id"].nunique())


def _snapshot_coverage(snapshot_id: str | None) -> dict[str, Any]:
    if not snapshot_id:
        return {}
    path = (
        PROJECT_ROOT
        / "data"
        / "snapshots"
        / "clean_full"
        / snapshot_id
        / "manifest.json"
    )
    if not path.is_file():
        return {}
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return manifest.get("coverage", {}) or {}


def _coverage(snapshot_id: str | None = None) -> dict[str, Any]:
    master = pd.read_parquet(PROJECT_ROOT / "data" / "clean_full" / "security_master.parquet")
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
    snapshot_coverage = _snapshot_coverage(snapshot_id)
    if snapshot_coverage:
        shares_count = int(snapshot_coverage.get("shareholding_stocks", 0))
        shares_missing = int(
            snapshot_coverage.get("shareholding_missing", max(0, len(ids) - shares_count))
        )
        actions_checked = int(
            (snapshot_coverage.get("corporate_action_coverage") or {}).get("checked", 0)
        )
    else:
        shares = pd.read_parquet(PROJECT_ROOT / "data" / "clean" / "shareholding.parquet")
        shares_count = shares["stock_id"].astype(str).nunique()
        shares_missing = len(ids) - shares_count
        actions_cov = (
            json.loads(
                (PROJECT_ROOT / "data" / "clean" / "corporate_actions_coverage.json").read_text(
                    encoding="utf-8"
                )
            ).get("stocks", {})
            if (PROJECT_ROOT / "data" / "clean" / "corporate_actions_coverage.json").is_file()
            else {}
        )
        actions_checked = len(actions_cov) if isinstance(actions_cov, dict) else 0
    status = candidates.set_index(candidates["stock_id"].astype(str))["status"]
    delisted = sum(str(status.get(stock, "")) == "delisted" for stock in ids)
    return {
        "stocks": len(ids),
        "universe_total": len(candidates),
        "delisted": delisted,
        "delisted_ratio": delisted / max(1, len(ids)),
        "shares": shares_count,
        "shares_missing": shares_missing,
        "shares_ratio": shares_count / max(1, len(ids)),
        "actions_checked": actions_checked,
        "actions_ratio": actions_checked / max(1, len(ids)),
        "industry": {
            "full": full.round(4).to_dict(),
            "sample": sample.round(4).to_dict(),
            "diff_pp": ((sample.reindex(full.index).fillna(0) - full) * 100).round(2).to_dict(),
        },
    }


def status() -> dict[str, Any]:
    config = _config()
    checkpoints = [int(item) for item in config.get("checkpoints", [])]
    current = _count()
    state = (
        json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if STATE_PATH.is_file()
        else {"done": []}
    )
    next_checkpoint = next(
        (item for item in checkpoints if str(item) not in state.get("done", [])),
        None,
    )
    return {"current": current, "checkpoints": checkpoints, "next": next_checkpoint, "state": state}


def write_report(
    checkpoint: int,
    *,
    snapshot_id: str,
    risk_report: Path,
) -> dict[str, Any]:
    coverage = _coverage(snapshot_id)
    readiness = evaluate(snapshot_id=snapshot_id, report=str(risk_report.relative_to(PROJECT_ROOT)))
    risk = json.loads(risk_report.read_text(encoding="utf-8"))
    validation = risk.get("validation", {}) or {}
    factor = validation.get("factor", {}) or {}
    payload = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "checkpoint": checkpoint,
        "snapshot_id": snapshot_id,
        "coverage": coverage,
        "readiness": readiness,
        "bias_record_only": True,
        "model": {
            "bias": factor.get("bias"),
            "lower": factor.get("lower"),
            "upper": factor.get("upper"),
            "cap_bias": (validation.get("factor_cap", {}) or {}).get("bias"),
            "bias_2019_2022": (validation.get("periods", {}) or {})
            .get("2019–2022", {})
            .get("bias"),
            "bias_2023_2024": (validation.get("periods", {}) or {})
            .get("2023–2024", {})
            .get("bias"),
            "mean_obs": risk.get("mean_obs"),
        },
        "note": "checkpoint 診斷；bias 僅供紀錄，不得用於調參；2025–2026 holdout 未使用。",
    }
    out = PROJECT_ROOT / str(_config().get("report_dir", "reports/checkpoints"))
    out.mkdir(parents=True, exist_ok=True)
    (out / f"checkpoint_{checkpoint}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        f"# Checkpoint {checkpoint:,}",
        "",
        f"產生時間：{payload['generated_at']}",
        f"snapshot：`{snapshot_id}`",
        f"股票數：{coverage['stocks']:,} / {coverage['universe_total']:,}",
        f"下市股：{coverage['delisted']:,}（{coverage['delisted_ratio']:.1%}）",
        f"股數：{coverage['shares']:,} 有資料"
        f"（{coverage.get('shares_ratio', 0):.1%}）；缺 {coverage['shares_missing']:,}",
        f"公司行動已查：{coverage['actions_checked']:,}"
        f"（{coverage.get('actions_ratio', 0):.1%}）",
        "",
        "## 覆蓋警訊",
        "",
        f"> 僅 {coverage['shares']:,}/{coverage['stocks']:,} 有股數、"
        f"{coverage['actions_checked']:,}/{coverage['stocks']:,} 已查公司行動；"
        "風險模型的 Size 覆蓋只有部分樣本，bias 不可與 306 snapshot 直接比較，也不作調參。",
        "",
        "## Readiness",
        "",
        f"- data_ready：**{readiness.get('data_ready')}**",
        f"- model_validated：**{readiness.get('model_validated')}**",
        f"- model_ready：**{readiness.get('model_ready')}**",
        "",
        "## 模型（僅記錄，不調參）",
        "",
        "> **bias 僅供紀錄，不是判斷或調參依據。** 檢查點之間只看覆蓋率與樣本代表性。",
        "",
        f"- 等權 bias：{payload['model']['bias']}",
        f"- 2019–2022：{payload['model']['bias_2019_2022']}",
        f"- 2023–2024：{payload['model']['bias_2023_2024']}",
        f"- 平均檔數：{payload['model']['mean_obs']}",
        "",
        "## 產業",
        "",
        "| 產業 | 全候選 | 樣本 | 差異 pp |",
        "|---|---:|---:|---:|",
        *[
            f"| {key} | {coverage['industry']['full'].get(key, 0):.1%} | "
            f"{coverage['industry']['sample'].get(key, 0):.1%} | "
            f"{coverage['industry']['diff_pp'].get(key, 0):+.1f} |"
            for key in coverage["industry"]["full"]
        ],
    ]
    (out / f"checkpoint_{checkpoint}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    state = status()["state"]
    done = set(state.get("done", []))
    done.add(str(checkpoint))
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps({"done": sorted(done)}, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="資料擴充檢查點")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    report = sub.add_parser("report")
    report.add_argument("--checkpoint", type=int, required=True)
    report.add_argument("--snapshot", required=True)
    report.add_argument("--risk-report", required=True)
    args = parser.parse_args()
    if args.command == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=2))
        return
    print(
        json.dumps(
            write_report(
                args.checkpoint,
                snapshot_id=args.snapshot,
                risk_report=PROJECT_ROOT / args.risk_report,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
