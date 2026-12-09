"""人工複核 True-gap classifier 的決策檔。

第一版是規則式初篩：
- 已知事件／IPO／pre-listing／股票股利：keep。
- 3428 光燿 2011-03-28～04-01 的 ±50% 來回：標成資料錯誤，先排除。
- 其餘 unexplained：open，需要官方參考價或逐筆人工確認。
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.config import PROJECT_ROOT

DATA_ERROR_CASES = {
    ("3428", "2011-03-28"),
    ("3428", "2011-03-29"),
    ("3428", "2011-03-31"),
    ("3428", "2011-04-01"),
}


def decide(row: pd.Series) -> tuple[str, str]:
    """回傳 decision 與 review note。"""
    verdict = str(row.get("verdict", ""))
    stock = str(row.get("stock_id", ""))
    date = str(row.get("date", ""))[:10]
    if verdict.startswith("known_") or verdict in {
        "ipo_first_5d",
        "pre_listing_emerging",
    }:
        return "keep", "已有事件／制度證據"
    if verdict == "known_stock_dividend":
        return "keep_as_total_return", "股票股利造成還原報酬 >11%，視為總報酬"
    if (stock, date) in DATA_ERROR_CASES:
        return "exclude_data_error", "價格在 30.40/60.20 間來回，疑似資料切換錯誤"
    if verdict.startswith("unexplained"):
        return "open", "查無官方參考價；保留旗標，暫不納入模型"
    return "open", "未分類"


def review(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, object]]:
    reviewed = frame.copy()
    decisions = reviewed.apply(decide, axis=1, result_type="expand")
    reviewed["decision"] = decisions[0]
    reviewed["review_note"] = decisions[1]
    summary = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "events": int(len(reviewed)),
        "by_decision": reviewed.groupby("decision").size().to_dict(),
        "open_by_stock": {
            f"{stock_id} {name}": int(count)
            for (stock_id, name), count in (
                reviewed.loc[reviewed["decision"] == "open"]
                .groupby(["stock_id", "name"])
                .size()
                .sort_values(ascending=False)
                .head(20)
                .items()
            )
        },
    }
    return reviewed, summary


def write_review(reviewed: pd.DataFrame, summary: dict[str, object], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    reviewed.to_csv(
        output / "gap_review_decisions.csv", index=False, encoding="utf-8-sig"
    )
    (output / "gap_review_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# True-gap 人工複核",
        "",
        f"產生時間：{summary['generated_at']}",
        f"事件：{summary['events']:,}",
        "",
        "## 決策",
        "",
        "| decision | 筆數 |",
        "|---|---:|",
        *[f"| {key} | {value:,} |" for key, value in summary["by_decision"].items()],
        "",
        "## 待查股票（open，前 20）",
        "",
        "| 股票 | 筆數 |",
        "|---|---:|",
        *[f"| {label} | {count:,} |" for label, count in summary["open_by_stock"].items()],
        "",
        "## 說明",
        "",
        "- 股票股利 4 筆已改判 `known_stock_dividend`，不列 outlier。",
        "- 3428 光燿 4 筆 ±50% 來回已標 `exclude_data_error`，不進模型。",
        "- 其餘 `open` 不是已解決；在官方參考價或逐筆確認前，`risk_eligible=false`。",
        "- 這份決策不改變 clean 價格，只影響風險模型的 eligibility。",
    ]
    (output / "GAP_MANUAL_REVIEW.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="人工複核 gap classification")
    parser.add_argument("--input", default="reports/data_quality/gap_classification.csv")
    parser.add_argument("--output", default="reports/data_quality")
    args = parser.parse_args()
    frame = pd.read_csv(PROJECT_ROOT / args.input)
    reviewed, summary = review(frame)
    write_review(reviewed, summary, PROJECT_ROOT / args.output)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
