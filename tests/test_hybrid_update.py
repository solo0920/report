"""混合更新流程順序測試；不發網路、不啟動子程序。"""

from __future__ import annotations

import sys

from src.ingest import hybrid_update


def test_hybrid_update_collects_then_finmind_then_merges(monkeypatch) -> None:
    calls: list[str] = []

    monkeypatch.setattr(hybrid_update, "load_config", lambda: object())
    monkeypatch.setattr(
        hybrid_update.official_daily,
        "collect",
        lambda: calls.append("collect") or {"trade_date": "2026-12-09", "outputs": {}},
    )
    monkeypatch.setattr(
        hybrid_update.official_merge,
        "run_merge",
        lambda cfg: calls.append("merge") or {"tables": {}},
    )
    monkeypatch.setattr(
        hybrid_update.subprocess,
        "run",
        lambda command, check: calls.append("finmind"),
    )
    monkeypatch.setattr(sys, "argv", ["hybrid_update", "--limit", "7"])

    hybrid_update.main()

    assert calls == ["collect", "finmind", "merge"]
