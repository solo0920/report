"""優先更新群組測試：成員載入、批次排序、與 preserve_order。"""

from __future__ import annotations

import pandas as pd

from src.config import load_config
from src.data.priority_groups import priority_group_ids, priority_groups, priority_stock_rank
from src.ingest import history_maintenance


def test_priority_groups_have_members_and_order() -> None:
    groups = priority_groups()
    assert groups["tw50"]["label"] == "台灣50群組"
    assert len(groups["tw50"]["members"]) == 50
    assert groups["barra"]["label"] == "Barra-style 投組"
    assert len(groups["barra"]["members"]) == 173
    ids = priority_group_ids()
    assert ids["tw50"][0] == "2330"
    rank = priority_stock_rank()
    assert rank["2330"] == 0
    assert rank["2330"] < rank[ids["barra"][-1]]


def test_select_batch_puts_priority_groups_first(monkeypatch) -> None:
    candidates = pd.DataFrame(
        [
            {"stock_id": "9001", "name": "其他1", "industry": "電子", "market": "twse", "group": "current"},
            {"stock_id": "0002", "name": "巴啦2", "industry": "金融", "market": "twse", "group": "current"},
            {"stock_id": "0001", "name": "台灣1", "industry": "半導體", "market": "twse", "group": "current"},
            {"stock_id": "9002", "name": "其他2", "industry": "傳產", "market": "twse", "group": "current"},
        ]
    )
    monkeypatch.setattr(history_maintenance, "load_full_candidates", lambda cfg: candidates)
    monkeypatch.setattr(history_maintenance, "priority_stock_rank", lambda: {"0001": 0, "0002": 1})
    monkeypatch.setattr(
        history_maintenance,
        "_latest_with_holdout",
        lambda cfg, table, column: {
            "9001": "2026-12-01",
            "0002": "2026-12-01",
            "0001": "2026-12-01",
            "9002": "2026-12-01",
        }
        if column == "date"
        else {
            "9001": "2026-10-01",
            "0002": "2026-10-01",
            "0001": "2026-10-01",
            "9002": "2026-10-01",
        },
    )
    monkeypatch.setattr(
        history_maintenance,
        "_checked_payload",
        lambda: {"twse_price_date": "2026-12-24", "twse_revenue_month": "2026-11"},
    )
    batch = history_maintenance.select_batch(load_config(), limit=2)
    assert batch["stock_id"].tolist() == ["0001", "0002"]
