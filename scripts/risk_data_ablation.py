"""固定 306 檔與同一批 raw cache，逐項比較資料處理對 risk bias 的影響。

只做資料處理 ablation，不調模型參數。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pandas as pd

from src.config import PROJECT_ROOT, load_config
from src.ingest.finmind import build_clean_tables
from src.ingest.full_universe import full_config, load_cached_data, load_full_candidates

SNAP_OLD = PROJECT_ROOT / "data" / "snapshots" / "clean_full" / "clean_full-20261209T085536+0800-8dc3f9f5"
SNAP_NEW = PROJECT_ROOT / "data" / "snapshots" / "clean_full" / "clean_full-20261209T104354+0800-a07ba747"
OUT = PROJECT_ROOT / "reports" / "risk_ablation"


def _prepare_variant(
    name: str,
    *,
    zero_price_missing: bool,
    actions_path: Path,
    shares_path: Path,
    universe: pd.DataFrame,
    collected: dict,
) -> Path:
    target = OUT / "data" / name
    target.mkdir(parents=True, exist_ok=True)
    cfg = full_config(load_config())
    actions = pd.read_parquet(actions_path)
    tables = build_clean_tables(
        cfg,
        universe,
        collected,
        actions=actions,
        zero_price_missing=zero_price_missing,
    )
    for table, frame in tables.items():
        frame.to_parquet(target / f"{table}.parquet", index=False)
    shutil.copy2(
        PROJECT_ROOT / "data" / "clean_full" / "benchmark_index.parquet",
        target / "benchmark_index.parquet",
    )
    governance = target / "governance"
    governance.mkdir(exist_ok=True)
    shutil.copy2(actions_path, governance / "corporate_actions.parquet")
    shutil.copy2(shares_path, governance / "shareholding.parquet")
    return target


def main() -> None:
    cfg = full_config(load_config())
    all_universe = load_full_candidates(load_config())
    stock_ids = set(
        pd.read_parquet(PROJECT_ROOT / "data" / "clean_full" / "security_master.parquet")[
            "stock_id"
        ].astype(str)
    )
    universe = all_universe.loc[all_universe["stock_id"].astype(str).isin(stock_ids)].copy()
    collected = load_cached_data(cfg, universe)
    OUT.mkdir(parents=True, exist_ok=True)
    old_actions = SNAP_OLD / "governance" / "corporate_actions.parquet"
    old_shares = SNAP_OLD / "governance" / "shareholding.parquet"
    new_actions = SNAP_NEW / "governance" / "corporate_actions.parquet"
    new_shares = SNAP_NEW / "governance" / "shareholding.parquet"
    variants = {
        "old_zero_old": (False, old_actions, old_shares),
        "zero_only": (True, old_actions, old_shares),
        "actions_only": (False, new_actions, old_shares),
        "zero_actions": (True, new_actions, old_shares),
        "zero_shares": (True, old_actions, new_shares),
        "zero_actions_shares": (True, new_actions, new_shares),
    }
    rows = []
    for name, (zero_missing, actions_path, shares_path) in variants.items():
        target = _prepare_variant(
            name,
            zero_price_missing=zero_missing,
            actions_path=actions_path,
            shares_path=shares_path,
            universe=universe,
            collected=collected,
        )
        output = OUT / "risk" / name
        subprocess.run(
            [
                ".venv/bin/python",
                "-m",
                "src.risk.run",
                "--clean-dir",
                str(target),
                "--start",
                "2013-01-01",
                "--end",
                "2024-12-31",
                "--output",
                str(output),
            ],
            cwd=PROJECT_ROOT,
            check=True,
        )
        summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
        validation = summary["validation"]
        rows.append(
            {
                "variant": name,
                "zero_price_missing": zero_missing,
                "actions": "new" if actions_path == new_actions else "old",
                "shares": "new" if shares_path == new_shares else "old",
                "mean_obs": summary["mean_obs"],
                "mean_r2": summary["mean_r2"],
                "bias": validation["factor"]["bias"],
                "cap_bias": validation["factor_cap"]["bias"],
                "bias_2019_2022": validation["periods"]["2019–2022"]["bias"],
                "bias_2023_2024": validation["periods"]["2023–2024"]["bias"],
            }
        )
        print(name, rows[-1], flush=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(OUT / "summary.csv", index=False, encoding="utf-8-sig")
    lines = [
        "# 風險模型資料處理 ablation",
        "",
        "固定 306 檔、同一批 raw cache；只改 zero-price、公司行動與股數覆蓋。",
        "",
        "| variant | zero-price | actions | shares | 平均檔數 | R² | 等權 bias | 市值加權 | 2019–22 | 2023–24 |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|",
        *[
            f"| {row.variant} | {row.zero_price_missing} | {row.actions} | {row.shares} | "
            f"{row.mean_obs:.1f} | {row.mean_r2:.3f} | {row.bias:.3f} | {row.cap_bias:.3f} | "
            f"{row.bias_2019_2022:.3f} | {row.bias_2023_2024:.3f} |"
            for row in frame.itertuples(index=False)
        ],
        "",
        "解讀：若 bias 只在 shares=new 時下降，主因是 Size 覆蓋；若只在 actions=new 時下降，主因是公司行動。",
    ]
    (OUT / "ABLATION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
