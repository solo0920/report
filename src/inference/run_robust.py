"""穩健性 R1–R8 入口。

R5（保守公告日）與 R7（不重疊報酬）與 pilot 主版本相同；R3（1–2 月合併）
尚未實作，會在表格中標記。其餘版本以 config/main.yaml 的預先登記設定執行。
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime

import pandas as pd

from src.config import load_config
from src.report import versions
from src.research import charts
from src.research.returns import attach_forward_returns, monthly_portfolios
from src.research.runner import robustness_table
from src.signals.build import build_features


def main() -> None:
    """CLI 入口：重算穩健性並更新 summary／圖表。"""
    parser = argparse.ArgumentParser(description="穩健性 R1–R8")
    parser.add_argument("--version", default=None, help="結果版本目錄")
    args = parser.parse_args()
    cfg = load_config()
    reports_dir = versions.output_dir(cfg, args.version)
    print(f"輸出結果版本：{reports_dir.name}", flush=True)
    print("建立主版本事件與月報酬…", flush=True)
    events = build_features(cfg)
    prices = pd.read_parquet(cfg.resolve_path("paths.clean_dir") / "daily_prices.parquet")
    event_returns = attach_forward_returns(events, prices, cfg)
    monthly, _ = monthly_portfolios(event_returns, cfg)

    print("執行 R1–R8…", flush=True)
    table = robustness_table(cfg, prices=prices, base_monthly=monthly)
    (reports_dir / "tables").mkdir(parents=True, exist_ok=True)
    (reports_dir / "robustness.json").write_text(
        json.dumps(
            json.loads(table.to_json(orient="records", force_ascii=False)),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    table.to_csv(reports_dir / "tables" / "robustness.csv", index=False)
    charts.plot_robustness(table, reports_dir / "figures" / "robustness.png")

    summary_path = reports_dir / "research_summary.json"
    if summary_path.is_file():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        summary["robustness"] = json.loads(
            table.to_json(orient="records", force_ascii=False)
        )
        summary["generated_at"] = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )
        summary_path.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
    print(table.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
