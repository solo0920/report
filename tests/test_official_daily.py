"""官方 OpenAPI 快照 collector 的正規化測試（不發網路請求）。"""

from __future__ import annotations

import json

import pandas as pd

from src.ingest import official_daily


def test_roc_date_and_month() -> None:
    assert official_daily._roc_date("1151209") == pd.Timestamp("2026-12-09")
    assert official_daily._roc_date("2026-12-09") == pd.Timestamp("2026-12-09")
    assert official_daily._roc_month("11510") == pd.Timestamp("2026-10-01")
    assert official_daily._roc_month("11501") == pd.Timestamp("2026-01-01")


def test_normalize_prices_twse_and_tpex() -> None:
    twse = official_daily.normalize_prices(
        [
            {
                "Date": "1151209",
                "Code": "2330",
                "Name": "台積電",
                "OpeningPrice": "1,000.00",
                "HighestPrice": "1,010.00",
                "LowestPrice": "995.00",
                "ClosingPrice": "1,005.00",
                "Change": "+5.00",
                "TradeVolume": "10,000",
                "TradeValue": "10,050,000",
            }
        ],
        source="twse",
        market="twse",
    )
    assert len(twse) == 1
    row = twse.iloc[0]
    assert row["stock_id"] == "2330"
    assert row["date"] == pd.Timestamp("2026-12-09")
    assert row["close_raw"] == 1005.0
    assert row["prev_close_raw"] == 1000.0
    assert row["volume_shares"] == 10000.0

    tpex = official_daily.normalize_prices(
        [
            {
                "Date": "1151209",
                "SecuritiesCompanyCode": "8069",
                "CompanyName": "元太",
                "Open": "200.00",
                "High": "205.00",
                "Low": "199.00",
                "Close": "203.00",
                "Change": "-2.00",
                "TradingShares": "1,200",
                "TransactionAmount": "243,600",
            }
        ],
        source="tpex",
        market="tpex",
    )
    assert tpex.iloc[0]["stock_id"] == "8069"
    assert tpex.iloc[0]["prev_close_raw"] == 205.0


def test_normalize_valuation_handles_twse_and_tpex_fields() -> None:
    twse = official_daily.normalize_valuation(
        [
            {
                "Date": "1151209",
                "Code": "2330",
                "Name": "台積電",
                "PEratio": "25.5",
                "PBratio": "6.2",
                "DividendYield": "1.8",
            }
        ],
        source="twse",
    )
    assert twse.iloc[0]["per"] == 25.5
    assert twse.iloc[0]["pbr"] == 6.2
    assert twse.iloc[0]["dividend_yield"] == 1.8

    tpex = official_daily.normalize_valuation(
        [
            {
                "Date": "1151209",
                "SecuritiesCompanyCode": "8069",
                "CompanyName": "元太",
                "PriceEarningRatio": "18.02",
                "PriceBookRatio": "1.59",
                "YieldRatio": "0.96",
            }
        ],
        source="tpex",
    )
    assert tpex.iloc[0]["stock_id"] == "8069"
    assert tpex.iloc[0]["per"] == 18.02
    assert tpex.iloc[0]["pbr"] == 1.59
    assert tpex.iloc[0]["dividend_yield"] == 0.96


def test_normalize_revenue_converts_thousand_twd_to_twd() -> None:
    frame = official_daily.normalize_revenue(
        [
            {
                "資料年月": "11510",
                "公司代號": "2330",
                "營業收入-當月營收": "1,000,000",
            }
        ]
    )
    assert frame.iloc[0]["revenue_month"] == pd.Timestamp("2026-10-01")
    assert frame.iloc[0]["revenue"] == 1_000_000_000.0
    assert frame.iloc[0]["announce_date"] is None


def test_collect_writes_manifest_and_filters_candidates(tmp_path, monkeypatch) -> None:
    def fake_fetch(url: str):
        if "STOCK_DAY_ALL" in url:
            return [
                {
                    "Date": "1151209",
                    "Code": "2330",
                    "Name": "台積電",
                    "OpeningPrice": "100",
                    "HighestPrice": "101",
                    "LowestPrice": "99",
                    "ClosingPrice": "100",
                    "Change": "0",
                    "TradeVolume": "10",
                    "TradeValue": "1000",
                },
                {
                    "Date": "1151209",
                    "Code": "030001",
                    "Name": "權證",
                    "OpeningPrice": "1",
                    "HighestPrice": "1",
                    "LowestPrice": "1",
                    "ClosingPrice": "1",
                    "Change": "0",
                    "TradeVolume": "1",
                    "TradeValue": "1",
                },
            ]
        if "tpex_mainboard_daily_close_quotes" in url:
            return [
                {
                    "Date": "1151209",
                    "SecuritiesCompanyCode": "8069",
                    "CompanyName": "元太",
                    "Open": "200",
                    "High": "205",
                    "Low": "199",
                    "Close": "203",
                    "Change": "-2",
                    "TradingShares": "1200",
                    "TransactionAmount": "243600",
                }
            ]
        if "BWIBBU_ALL" in url:
            return [
                {
                    "Date": "1151209",
                    "Code": "2330",
                    "Name": "台積電",
                    "PEratio": "25",
                    "PBratio": "6",
                    "DividendYield": "2",
                }
            ]
        if "tpex_mainboard_peratio_analysis" in url:
            return [
                {
                    "Date": "1151209",
                    "SecuritiesCompanyCode": "8069",
                    "CompanyName": "元太",
                    "PriceEarningRatio": "18",
                    "PriceBookRatio": "1.5",
                    "YieldRatio": "1",
                }
            ]
        return [
            {
                "出表日期": "1151117",
                "資料年月": "11510",
                "公司代號": "2330",
                "營業收入-當月營收": "1000",
            }
        ]

    monkeypatch.setattr(official_daily, "_fetch_json", fake_fetch)
    monkeypatch.setattr(official_daily, "_candidate_ids", lambda: {"2330", "8069"})
    manifest = official_daily.collect(output_root=tmp_path)
    assert manifest["trade_date"] == "2026-12-09"
    assert manifest["sources"]["twse_price"] == 2
    assert manifest["outputs"]["prices"]["rows"] == 2
    assert manifest["outputs"]["valuation"]["rows"] == 2
    assert manifest["outputs"]["monthly_revenue"]["rows"] == 1

    target = tmp_path / "2026-12-09"
    prices = pd.read_parquet(target / "prices.parquet")
    assert set(prices["stock_id"]) == {"2330", "8069"}
    revenue = pd.read_parquet(target / "monthly_revenue.parquet")
    assert revenue.iloc[0]["revenue"] == 1_000_000.0
    payload = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    assert payload["note"].startswith("staging only")
