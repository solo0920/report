"""公司行動還原後的雙向對帳。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from src.config import PROJECT_ROOT
from src.obs.runlog import run as run_log


def reconcile(clean_dir: Path, actions_path: Path) -> dict[str, object]:
    prices = pd.read_parquet(clean_dir / "daily_prices.parquet")
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices.sort_values(["stock_id", "date"])
    prices["ret"] = prices.groupby("stock_id")["close_adj"].pct_change(fill_method=None)
    actions = pd.read_parquet(actions_path) if actions_path.is_file() else pd.DataFrame()
    action_rows: list[dict[str, object]] = []
    if not actions.empty:
        actions["event_date"] = pd.to_datetime(actions["event_date"])
        for row in actions.itertuples(index=False):
            stock = str(row.stock_id)
            event = pd.Timestamp(row.event_date)
            stock_prices = prices.loc[prices["stock_id"].astype(str) == stock]
            event_rows = stock_prices.loc[stock_prices["date"] == event]
            if event_rows.empty:
                continue
            ret = float(event_rows["ret"].iloc[0])
            action_rows.append(
                {
                    "stock_id": stock,
                    "event_date": str(event.date()),
                    "action_type": row.action_type,
                    "return": ret,
                    "before_price": float(row.before_price),
                    "after_price": float(row.after_price),
                }
            )
    flags = prices.loc[prices["ret"].abs() > 0.11].copy()
    return {
        "actions": action_rows,
        "residual_action_jumps": [item for item in action_rows if abs(float(item["return"])) > 0.11],
        "abnormal_count": int(len(flags)),
        "abnormal_stocks": int(flags["stock_id"].nunique()),
        "top": flags.reindex(flags["ret"].abs().sort_values(ascending=False).index)
        .head(20)
        .loc[:, ["stock_id", "date", "ret"]]
        .assign(date=lambda frame: frame["date"].dt.strftime("%Y-%m-%d"))
        .to_dict("records"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="公司行動還原對帳")
    parser.add_argument("--clean-dir", default="data/clean_full")
    parser.add_argument("--actions", default="data/clean/corporate_actions.parquet")
    parser.add_argument("--output", default="reports/risk_v1/action_reconciliation.json")
    args = parser.parse_args()
    with run_log(
        "action_quality",
        trigger="schedule",
        metadata={"clean_dir": args.clean_dir, "actions": args.actions},
    ) as logger:
        with logger.step("reconcile", "validate"):
            result = reconcile(
                PROJECT_ROOT / args.clean_dir, PROJECT_ROOT / args.actions
            )
        path = PROJECT_ROOT / args.output
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.finish(
            counts={
                "abnormal_count": result["abnormal_count"],
                "abnormal_stocks": result["abnormal_stocks"],
                "residual_action_jumps": len(result["residual_action_jumps"]),
            },
            artifacts=[str(path)],
        )
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "top"},
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
