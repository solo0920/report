"""Approximate TWSE index weight from official shares and closes.

This is a display-only estimate: it uses total shares outstanding and total
market capitalisation, not free-float-adjusted weights.  It is deliberately
labelled as an estimate in the report.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT
from src.ingest.official_profile import load_profile


def official_snapshot_dirs() -> list[Path]:
    root = PROJECT_ROOT / "data" / "official"
    if not root.is_dir():
        return []
    return sorted(path for path in root.iterdir() if path.is_dir())


def latest_twse_prices() -> tuple[pd.DataFrame, str | None]:
    """Return the latest official TWSE price snapshot (one row per stock)."""
    for directory in reversed(official_snapshot_dirs()):
        path = directory / "prices.parquet"
        if not path.is_file():
            continue
        frame = pd.read_parquet(path)
        if "market" not in frame.columns or "close_raw" not in frame.columns:
            continue
        twse = frame.loc[frame["market"].astype(str).str.lower() == "twse"].copy()
        if twse.empty:
            continue
        twse["date"] = pd.to_datetime(twse["date"], errors="coerce")
        latest = twse.sort_values("date").groupby("stock_id", as_index=False).tail(1)
        as_of = latest["date"].max()
        return latest.reset_index(drop=True), as_of.date().isoformat() if pd.notna(as_of) else None
    return pd.DataFrame(), None


def compute_weight(profiles: pd.DataFrame, prices: pd.DataFrame) -> dict[str, Any] | None:
    """Compute a single stock's total-market-cap weight from prepared frames."""
    if profiles.empty or prices.empty:
        return None
    needed_profiles = {"stock_id", "shares_issued"}
    needed_prices = {"stock_id", "close_raw"}
    if not needed_profiles <= set(profiles.columns) or not needed_prices <= set(prices.columns):
        return None
    merged = prices.loc[:, ["stock_id", "close_raw", "date"]].merge(
        profiles.loc[:, ["stock_id", "shares_issued"]],
        on="stock_id",
        how="left",
    )
    merged["shares_issued"] = pd.to_numeric(merged["shares_issued"], errors="coerce")
    merged["close_raw"] = pd.to_numeric(merged["close_raw"], errors="coerce")
    merged = merged.dropna(subset=["shares_issued", "close_raw"])
    if merged.empty:
        return None
    merged["market_cap_twd"] = merged["shares_issued"] * merged["close_raw"]
    total = float(merged["market_cap_twd"].sum())
    if total <= 0:
        return None
    return {
        "total_market_cap_twd": total,
        "stocks": merged.loc[:, ["stock_id", "market_cap_twd"]].copy(),
    }


@lru_cache(maxsize=1)
def twse_market_cap() -> dict[str, Any] | None:
    """Cached TWSE market-cap table from the latest official snapshot."""
    profiles = load_profile()
    prices, as_of = latest_twse_prices()
    payload = compute_weight(profiles, prices)
    if payload is None:
        return None
    payload["as_of"] = as_of
    payload["method"] = "total market cap; free-float not applied"
    payload["source"] = "TWSE OpenAPI t187ap03_L + prices snapshot"
    return payload


def stock_index_weight(stock_id: str) -> dict[str, Any] | None:
    """Return one stock's estimated market cap and weight."""
    payload = twse_market_cap()
    if payload is None:
        return None
    stocks = payload["stocks"]
    row = stocks.loc[stocks["stock_id"].astype(str) == str(stock_id)]
    if row.empty:
        return None
    cap = float(row["market_cap_twd"].iloc[0])
    return {
        "as_of": payload.get("as_of"),
        "market_cap_twd": cap,
        "index_weight": cap / float(payload["total_market_cap_twd"]),
        "method": payload.get("method"),
        "source": payload.get("source"),
    }
