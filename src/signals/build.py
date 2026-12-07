"""建立特徵表：SURP、訊號／進場日、法人籌碼時窗。

使用方式（資料清洗完成後）：
    uv run python -m src.signals.build

輸入契約（data/clean/）：
    monthly_revenue.parquet, daily_prices.parquet, institutional_flows.parquet
輸出：
    data/features/events.parquet
"""

from __future__ import annotations

import pandas as pd

from src.config import Config, load_config
from src.schemas import (
    DAILY_PRICES,
    DAILY_VALUATION,
    INSTITUTIONAL_FLOWS,
    MONTHLY_REVENUE,
    validate_table,
)
from src.signals.chips import compute_chip_features
from src.signals.controls import attach_controls
from src.signals.dates import resolve_entry_dates, trading_days_from_prices
from src.signals.surp import compute_surp


def build_features(cfg: Config) -> pd.DataFrame:
    """讀取清洗後資料，產生事件層特徵表（僅保留有進場日的樣本）。"""
    clean_dir = cfg.resolve_path("paths.clean_dir")
    revenue = pd.read_parquet(clean_dir / "monthly_revenue.parquet")
    prices = pd.read_parquet(clean_dir / "daily_prices.parquet")
    flows = pd.read_parquet(clean_dir / "institutional_flows.parquet")
    valuation = pd.read_parquet(clean_dir / "daily_valuation.parquet")

    validate_table(revenue, MONTHLY_REVENUE)
    validate_table(prices, DAILY_PRICES)
    validate_table(flows, INSTITUTIONAL_FLOWS)
    validate_table(valuation, DAILY_VALUATION)

    surp = compute_surp(revenue, cfg)
    events = resolve_entry_dates(surp, trading_days_from_prices(prices), cfg)
    features = compute_chip_features(events, flows, prices, cfg)
    features = attach_controls(features, prices, valuation, cfg)

    missing_entry = int(features["entry_date"].isna().sum())
    if missing_entry:
        print(
            f"排除 {missing_entry:,} 筆無進場日事件"
            "（主版本缺公告日或超過交易日曆；請檢查資料品質報告）"
        )
    return features.loc[features["entry_date"].notna()].reset_index(drop=True)


def main() -> None:
    """CLI 入口：建立並寫出事件特徵表。"""
    cfg = load_config()
    features = build_features(cfg)
    output = cfg.resolve_path("paths.feature_dir") / "events.parquet"
    output.parent.mkdir(parents=True, exist_ok=True)
    features.to_parquet(output, index=False)
    print(f"寫出 {len(features):,} 筆特徵 → {output}")


if __name__ == "__main__":
    main()
