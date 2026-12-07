"""主版本檢定入口（TASKS 第 3 週）。

尚未實作：等待第 1 週資料管線與第 2 週特徵表完成。
規格見 SPEC.md 第 7 節；參數見 config/main.yaml。
"""

from __future__ import annotations


def main() -> None:
    """CLI 入口；目前明確失敗，避免誤用未完成的分析。"""
    raise SystemExit(
        "主版本檢定尚未實作（TASKS 第 3 週）。"
        "請先完成資料管線與 src/signals/build.py 的特徵表。"
    )


if __name__ == "__main__":
    main()
