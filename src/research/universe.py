"""宇宙層統計：資料覆蓋、SURP、Q5 入選與報酬貢獻。

這些表會寫入每個結果版本目錄的 `tables/`，供宇宙瀏覽頁與報告重現使用；
不從 `data/features/` 即時推導，避免未來資料變動改變已凍結版本的數字。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.config import Config
from src.research.returns import capped_weights


def build_universe_tables(
    cfg: Config,
    universe: pd.DataFrame,
    master: pd.DataFrame,
    prices: pd.DataFrame,
    revenue: pd.DataFrame,
    flows: pd.DataFrame,
    panel: pd.DataFrame,
    output_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """建立 universe_stats 與 q5_contributions，並寫入 output_dir/tables。

    輸入：
      - universe：固定宇宙清單（含 selection_reason、selected_as_of）。
      - master：security_master（含近似下市日）。
      - prices/revenue/flows：清洗後資料，用於覆蓋統計。
      - panel：monthly_portfolios 回傳的事件面板（含 group）。
    輸出： (universe_stats, q5_contributions)，同時寫出 CSV。
    """
    table_dir = output_dir / "tables"
    table_dir.mkdir(parents=True, exist_ok=True)

    price_stats = prices.groupby("stock_id")["date"].agg(["min", "max", "count"])
    price_stats.columns = ["price_start", "price_end", "price_days"]
    revenue_stats = revenue.groupby("stock_id")["revenue_month"].agg(["min", "max", "count"])
    revenue_stats.columns = ["revenue_start", "revenue_end", "revenue_months"]
    flow_stats = flows.groupby("stock_id")["date"].count().rename("flow_days")
    master_slim = master.loc[:, ["stock_id", "listing_date", "delisting_date"]]

    q5 = panel.loc[
        (panel["group"] == 5)
        & panel["gross_return"].notna()
        & panel["adv60_twd"].notna()
    ].copy()
    contribution_rows: list[dict[str, object]] = []
    for period, bucket in q5.groupby("revenue_month", sort=True):
        weights = capped_weights(bucket, cfg)
        for row in bucket.itertuples(index=False):
            weight = float(weights.get(str(row.stock_id), 0.0))
            if weight == 0.0:
                continue
            contribution_rows.append(
                {
                    "revenue_month": period,
                    "entry_date": row.entry_date,
                    "stock_id": str(row.stock_id),
                    "weight": weight,
                    "gross_return": float(row.gross_return),
                    "contribution": weight * float(row.gross_return),
                    "surp": float(row.surp),
                }
            )
    contributions = pd.DataFrame(contribution_rows)
    if contributions.empty:
        contributions = pd.DataFrame(
            columns=[
                "revenue_month",
                "entry_date",
                "stock_id",
                "weight",
                "gross_return",
                "contribution",
                "surp",
            ]
        )
        q5_agg = pd.DataFrame(
            columns=["stock_id", "q5_months", "q5_contribution", "q5_contribution_share"]
        )
    else:
        q5_agg = (
            contributions.groupby("stock_id")
            .agg(
                q5_months=("revenue_month", "nunique"),
                q5_contribution=("contribution", "sum"),
            )
            .reset_index()
        )
        total = float(q5_agg["q5_contribution"].sum())
        q5_agg["q5_contribution_share"] = (
            q5_agg["q5_contribution"] / total if total != 0 else np.nan
        )

    surp_stats = (
        panel.loc[panel["surp"].notna()]
        .groupby("stock_id")["surp"]
        .agg(["mean", "count"])
        .rename(columns={"mean": "avg_surp", "count": "surp_events"})
    )

    stats = universe.copy()
    stats["stock_id"] = stats["stock_id"].astype(str)
    stats = stats.drop(columns=["listing_date", "delisting_date"], errors="ignore")
    if "selection_reason" not in stats.columns:
        stats["selection_reason"] = "full_candidate"
    if "selected_as_of" not in stats.columns:
        stats["selected_as_of"] = "—"
    stats = stats.merge(master_slim, on="stock_id", how="left")
    stats = stats.merge(price_stats, on="stock_id", how="left")
    stats = stats.merge(revenue_stats, on="stock_id", how="left")
    stats = stats.merge(flow_stats, on="stock_id", how="left")
    stats = stats.merge(surp_stats, on="stock_id", how="left")
    stats = stats.merge(q5_agg, on="stock_id", how="left")
    stats["q5_months"] = stats["q5_months"].fillna(0).astype(int)
    stats["q5_contribution"] = stats["q5_contribution"].fillna(0.0)
    stats["q5_contribution_share"] = stats["q5_contribution_share"].fillna(0.0)
    stats["delisting_date_approx"] = stats["delisting_date"].notna()
    stats["price_days"] = stats["price_days"].fillna(0).astype(int)
    stats["revenue_months"] = stats["revenue_months"].fillna(0).astype(int)
    stats["flow_days"] = stats["flow_days"].fillna(0).astype(int)
    stats["surp_events"] = stats["surp_events"].fillna(0).astype(int)

    ordered = [
        "stock_id",
        "name",
        "industry",
        "market",
        "group",
        "selection_reason",
        "selected_as_of",
        "listing_date",
        "delisting_date",
        "delisting_date_approx",
        "price_start",
        "price_end",
        "price_days",
        "revenue_start",
        "revenue_end",
        "revenue_months",
        "flow_days",
        "surp_events",
        "avg_surp",
        "q5_months",
        "q5_contribution",
        "q5_contribution_share",
    ]
    for column in ordered:
        if column not in stats:
            stats[column] = np.nan
    stats = stats.loc[:, ordered].sort_values("stock_id").reset_index(drop=True)

    stats.to_csv(table_dir / "universe_stats.csv", index=False)
    contributions.sort_values(["revenue_month", "stock_id"]).to_csv(
        table_dir / "q5_contributions.csv", index=False
    )
    return stats, contributions
