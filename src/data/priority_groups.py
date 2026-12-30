"""歷史資料頁的優先更新群組。

- ``tw50``：以最新官方快照（TWSE 收盤價 × 已發行股數）計算的市值前 50 大。
  這是本機可重算的代理群組，不宣稱為 0050 官方成分股。
- ``barra``：Reduced Barra-style 實際代入示例的等權投組成員。

本模組只讀取本地 official／reports 快取，不呼叫外部網路。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.config import PROJECT_ROOT

CONFIG_PATH = PROJECT_ROOT / "config" / "priority_groups.yaml"
CANDIDATES_PATH = PROJECT_ROOT / "config" / "full_universe_candidates.csv"


def _specs() -> list[dict[str, Any]]:
    if not CONFIG_PATH.is_file():
        return []
    payload = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
    rows = payload.get("groups", []) if isinstance(payload, dict) else []
    return [row for row in rows if isinstance(row, dict) and row.get("key")]


def _candidate_ids() -> set[str]:
    if not CANDIDATES_PATH.is_file():
        return set()
    frame = pd.read_csv(CANDIDATES_PATH, dtype={"stock_id": "string"})
    return {str(item) for item in frame["stock_id"].dropna()}


def _latest_official_snapshot() -> Path | None:
    root = PROJECT_ROOT / "data" / "official"
    if not root.is_dir():
        return None
    snapshots = [
        path
        for path in root.iterdir()
        if path.is_dir() and (path / "prices.parquet").is_file()
    ]
    return max(snapshots, key=lambda path: path.name) if snapshots else None


def _top_market_cap(spec: dict[str, Any]) -> dict[str, Any]:
    snapshot = _latest_official_snapshot()
    profile_path = PROJECT_ROOT / "data" / "official" / "company_profile" / "twse_listed.parquet"
    if snapshot is None or not profile_path.is_file():
        return {"members": [], "as_of": None, "source": "本機官方快照不足"}
    prices = pd.read_parquet(snapshot / "prices.parquet")
    profile = pd.read_parquet(profile_path)
    if prices.empty or profile.empty:
        return {"members": [], "as_of": None, "source": "本機官方快照不足"}
    required = {"stock_id", "market", "close_raw"}
    if not required <= set(prices.columns) or not {"stock_id", "shares_issued"} <= set(profile.columns):
        return {"members": [], "as_of": None, "source": "官方欄位不足"}
    market = str(spec.get("market") or "twse").lower()
    limit = int(spec.get("limit") or 50)
    candidates = _candidate_ids()
    merged = prices.loc[prices["market"].astype(str).str.lower() == market].merge(
        profile.loc[:, ["stock_id", "shares_issued"]],
        on="stock_id",
        how="left",
    )
    if candidates:
        merged = merged.loc[merged["stock_id"].astype(str).isin(candidates)]
    merged = merged.copy()
    merged["stock_id"] = merged["stock_id"].astype(str)
    merged["close_raw"] = pd.to_numeric(merged["close_raw"], errors="coerce")
    merged["shares_issued"] = pd.to_numeric(merged["shares_issued"], errors="coerce")
    merged["market_cap"] = merged["close_raw"] * merged["shares_issued"]
    merged = merged.dropna(subset=["market_cap"]).sort_values(
        ["market_cap", "stock_id"], ascending=[False, True]
    )
    top = merged.head(max(1, limit))
    members = [
        {
            "stock_id": str(row.stock_id),
            "name": str(row.name or "").strip(),
            "market": str(row.market or market),
        }
        for row in top.itertuples(index=False)
    ]
    as_of = None
    if "date" in top.columns and not top.empty:
        as_of = pd.Timestamp(top["date"].max()).date().isoformat()
    return {
        "members": members,
        "as_of": as_of,
        "source": (
            f"{snapshot.name} TWSE STOCK_DAY_ALL × t187ap03_L 發行股數"
            "（本機市值前 50 大；非 0050 官方成分股）"
        ),
    }


def _barra_members(spec: dict[str, Any]) -> dict[str, Any]:
    relative = str(spec.get("path") or "").strip()
    path = PROJECT_ROOT / relative if relative else None
    if path is None or not path.is_file():
        return {"members": [], "as_of": None, "source": relative or "找不到 worked_example.json"}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"members": [], "as_of": None, "source": relative}
    models = payload.get("models") or {}
    model_id = str(spec.get("model_id") or "")
    example = models.get(model_id) or {}
    if not example or example.get("kind") != "factor":
        example = next(
            (item for item in models.values() if isinstance(item, dict) and item.get("kind") == "factor"),
            {},
        )
    rows = example.get("exposure_rows") or []
    members = sorted(
        (
            {
                "stock_id": str(row.get("stock_id") or ""),
                "name": str(row.get("name") or "").strip(),
            }
            for row in rows
            if isinstance(row, dict) and row.get("stock_id")
        ),
        key=lambda item: item["stock_id"],
    )
    return {
        "members": members,
        "as_of": example.get("as_of") or example.get("exposure_as_of"),
        "source": f"{relative} · {model_id or example.get('model_id') or 'factor'}",
    }


def _resolve(spec: dict[str, Any]) -> dict[str, Any]:
    kind = str(spec.get("kind") or "")
    if kind == "top_market_cap":
        detail = _top_market_cap(spec)
    elif kind == "barra_worked_example":
        detail = _barra_members(spec)
    else:
        detail = {"members": [], "as_of": None, "source": f"未知群組類型：{kind}"}
    return {
        "key": str(spec.get("key") or ""),
        "label": str(spec.get("label") or spec.get("key") or ""),
        "description": str(spec.get("description") or ""),
        "caveat": str(spec.get("caveat") or ""),
        "as_of": detail.get("as_of"),
        "source": detail.get("source") or "",
        "members": detail.get("members") or [],
    }


def priority_groups() -> dict[str, dict[str, Any]]:
    """回傳所有優先群組（含成員清單）；失敗時回傳空成員而非拋錯。"""
    result: dict[str, dict[str, Any]] = {}
    for spec in _specs():
        group = _resolve(spec)
        if group["key"]:
            result[group["key"]] = group
    return result


def priority_group_ids() -> dict[str, list[str]]:
    """各群組的股票代號清單，維持設定檔中的群組順序。"""
    return {
        key: [str(member["stock_id"]) for member in group.get("members", [])]
        for key, group in priority_groups().items()
    }


def priority_stock_rank() -> dict[str, int]:
    """優先更新順位：先台灣50群組，再 Barra-style 投組，其餘未列者不在表內。"""
    ranks: dict[str, int] = {}
    for ids in priority_group_ids().values():
        for stock_id in ids:
            if stock_id not in ranks:
                ranks[stock_id] = len(ranks)
    return ranks
