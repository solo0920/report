"""個股財務分析：估值、會計比率、DuPont 與風險特徵。

限制：
- 財報為期別資料，FinMind 未提供可驗證公告日；僅供描述，不用於回測（Q29）。
- 單檔 Sharpe／Treynor 依 AGENTS.md 規則 10 不提供；只提供波動、beta、相關性。
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def financial_analysis(
    financials: pd.DataFrame,
    valuation: pd.DataFrame,
    prices: pd.DataFrame,
    benchmark: pd.DataFrame,
    stock_id: str,
) -> dict[str, object]:
    """由三大報表計算財務比率與風險特徵。"""
    pivot = (
        financials.loc[financials["stock_id"].astype(str) == str(stock_id)]
        .pivot_table(index="date", columns=["statement", "type"], values="value", aggfunc="last")
        .sort_index()
    )
    pivot.columns = [f"{statement}:{type_}" for statement, type_ in pivot.columns]
    if pivot.empty:
        return {"stock_id": stock_id, "periods": [], "notes": ["此股票尚無財報資料"]}

    def col(name: str, fallback: str | None = None) -> pd.Series:
        if name in pivot.columns:
            return pivot[name].astype(float)
        if fallback and fallback in pivot.columns:
            return pivot[fallback].astype(float)
        return pd.Series(np.nan, index=pivot.index, dtype=float)

    def average(series: pd.Series) -> pd.Series:
        return ((series + series.shift(1)) / 2.0).fillna(series)

    revenue = col("income:Revenue")
    gross_profit = col("income:GrossProfit")
    operating_income = col("income:OperatingIncome")
    net_income = col(
        "income:IncomeAfterTaxes",
        "income:TotalConsolidatedProfitForThePeriod",
    )
    pretax_income = col("income:PreTaxIncome")
    ebit = operating_income
    eps = col("income:EPS")
    cogs = col("income:CostOfGoodsSold")
    assets = col("balance:TotalAssets")
    liabilities = col("balance:Liabilities")
    equity = col("balance:Equity", "balance:EquityAttributableToOwnersOfParent")
    current_assets = col("balance:CurrentAssets")
    current_liabilities = col("balance:CurrentLiabilities")
    inventories = col("balance:Inventories")
    receivables = col("balance:AccountsReceivableNet")
    operating_cash = col("cashflow:NetCashInflowFromOperatingActivities")

    avg_assets = average(assets)
    avg_equity = average(equity)
    net_margin = net_income / revenue
    tax_burden = net_income / pretax_income
    interest_burden = pretax_income / ebit
    ebit_margin = ebit / revenue
    asset_turnover = revenue * 4.0 / avg_assets
    equity_multiplier = avg_assets / avg_equity
    roe = net_income * 4.0 / avg_equity
    roa = net_income * 4.0 / avg_assets
    dupont_roe = tax_burden * interest_burden * ebit_margin * asset_turnover * equity_multiplier

    periods = pd.DataFrame(
        {
            "date": pivot.index.strftime("%Y-%m-%d"),
            "revenue_twd": revenue,
            "gross_profit_twd": gross_profit,
            "operating_income_twd": operating_income,
            "net_income_twd": net_income,
            "eps": eps,
            "gross_margin": gross_profit / revenue,
            "operating_margin": operating_income / revenue,
            "net_margin": net_margin,
            "roe": roe,
            "roa": roa,
            "tax_burden": tax_burden,
            "interest_burden": interest_burden,
            "ebit_margin": ebit_margin,
            "asset_turnover": asset_turnover,
            "equity_multiplier": equity_multiplier,
            "dupont_roe": dupont_roe,
            "debt_ratio": liabilities / assets,
            "current_ratio": current_assets / current_liabilities,
            "quick_ratio": (current_assets - inventories) / current_liabilities,
            "inventory_turnover": cogs * 4.0 / average(inventories),
            "receivable_turnover": revenue * 4.0 / average(receivables),
            "operating_cash_flow_twd": operating_cash,
            "revenue_yoy": revenue.pct_change(4, fill_method=None),
            "net_income_yoy": net_income.pct_change(4, fill_method=None),
            "eps_yoy": eps.pct_change(4, fill_method=None),
        }
    )
    records = _records(periods.tail(12).iloc[::-1])
    latest = records[0] if records else {}

    valuation_latest = _latest_valuation(valuation, stock_id)
    risk = _risk_profile(prices, benchmark, stock_id)
    return {
        "stock_id": stock_id,
        "periods": records,
        "latest": latest,
        "dupont": {
            "date": latest.get("date"),
            "tax_burden": latest.get("tax_burden"),
            "interest_burden": latest.get("interest_burden"),
            "ebit_margin": latest.get("ebit_margin"),
            "asset_turnover": latest.get("asset_turnover"),
            "equity_multiplier": latest.get("equity_multiplier"),
            "roe": latest.get("dupont_roe"),
        },
        "valuation": valuation_latest,
        "risk": risk,
        "notes": [
            "財報為期別資料；FinMind 未提供逐檔公告日，僅供描述，不用於回測（Q29）。",
            "單檔 Sharpe／Treynor 依專案規則不提供；此處只列波動、beta 與相關性。",
            "ROE／ROA／資產週轉以單季值年化；平均值使用期初與期末。",
            "DuPont 的 EBIT 以營業利益近似；利息負擔＝稅前淨利 ÷ EBIT。",
        ],
    }


def _latest_valuation(valuation: pd.DataFrame, stock_id: str) -> dict[str, object]:
    frame = valuation.loc[valuation["stock_id"].astype(str) == str(stock_id)].copy()
    if frame.empty:
        return {}
    frame["date"] = pd.to_datetime(frame["date"])
    row = frame.sort_values("date").iloc[-1]
    pe = _float(row.get("per"))
    pbr = _float(row.get("pbr"))
    dividend = _float(row.get("dividend_yield"))
    if dividend is not None:
        dividend = dividend / 100.0
    return {
        "date": pd.Timestamp(row["date"]).strftime("%Y-%m-%d"),
        "pe": pe,
        "pbr": pbr,
        "dividend_yield": dividend,
        "earnings_yield": (1.0 / pe) if pe and pe != 0 else None,
        "book_to_market": (1.0 / pbr) if pbr and pbr != 0 else None,
    }


def _risk_profile(
    prices: pd.DataFrame, benchmark: pd.DataFrame, stock_id: str, window: int = 252
) -> dict[str, object]:
    stock = prices.loc[prices["stock_id"].astype(str) == str(stock_id)].copy()
    if stock.empty or benchmark.empty:
        return {}
    stock["date"] = pd.to_datetime(stock["date"])
    bench = benchmark.copy()
    bench["date"] = pd.to_datetime(bench["date"])
    stock_returns = (
        stock.sort_values("date").set_index("date")["close_adj"].pct_change().dropna()
    )
    bench_returns = (
        bench.sort_values("date").set_index("date")["close"].pct_change().dropna()
    )
    frame = pd.concat(
        [stock_returns.rename("stock"), bench_returns.rename("benchmark")], axis=1
    ).dropna().tail(window)
    if len(frame) < 30:
        return {"window_days": int(len(frame))}
    stock_std = float(frame["stock"].std(ddof=1))
    bench_var = float(frame["benchmark"].var(ddof=1))
    beta = (
        float(frame["stock"].cov(frame["benchmark"]) / bench_var)
        if bench_var > 0
        else None
    )
    return {
        "window_days": int(len(frame)),
        "annualized_volatility": stock_std * float(np.sqrt(252)),
        "beta_vs_taiex": beta,
        "correlation_vs_taiex": float(frame["stock"].corr(frame["benchmark"])),
    }


def _records(frame: pd.DataFrame) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for row in frame.to_dict(orient="records"):
        records.append({key: _value(value) for key, value in row.items()})
    return records


def _value(value: object) -> object:
    if isinstance(value, (np.floating, float)):
        return None if not np.isfinite(float(value)) else float(value)
    if isinstance(value, np.integer):
        return int(value)
    return value


def _float(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None
