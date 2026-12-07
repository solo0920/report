"""資料抓取入口（TASKS 第 1 週）。

D1 尚未決定：需先確認資料來源（FinMind 等 API 或公開資料爬取），以及
「實際公告日」是否能取得並驗證。在那之前不實作任何抓取邏輯，
避免以無法驗證的欄位悄悄推進主版本（SPEC 第 4 節、AGENTS.md 規則 7）。
"""

from __future__ import annotations


def main() -> None:
    """CLI 入口；D1 未決前明確失敗。"""
    raise SystemExit(
        "資料來源尚未決定（TASKS D1）。"
        "請先完成 docs/open_questions.md Q1，再實作 src/ingest。"
    )


if __name__ == "__main__":
    main()
