"""主研究流程：特徵 → 報酬 → 統計檢定 → 圖表 → 報告。"""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.backtest.costs import trade_cost
from src.config import Config, load_config
from src.inference.ic import cross_sectional_ic, ic_summary
from src.report import versions
from src.research import charts
from src.research.metrics import (
    alpha_beta,
    concentration_table,
    double_sort,
    environment_table,
    fama_macbeth,
    ic_table,
    multiple_testing_table,
    performance_stats,
)
from src.research.returns import attach_forward_returns, monthly_portfolios
from src.research.universe import build_universe_tables
from src.signals.build import build_features
from src.signals.dates import trading_days_from_prices

FIGURE_FILES = {
    "performance": ("累積報酬與回撤", "figures/performance.png"),
    "quintiles": ("SURP 五分組月均報酬", "figures/quintiles.png"),
    "ic": ("SURP 月頻 IC", "figures/ic.png"),
    "event_time": ("事件時間報酬", "figures/event_time.png"),
    "double_sort": ("SURP × 籌碼雙重排序", "figures/double_sort.png"),
    "environments": ("分環境績效", "figures/environments.png"),
    "robustness": ("穩健性 R1–R8", "figures/robustness.png"),
    "capacity": ("容量敏感度", "figures/capacity.png"),
}


def run_main(cfg: Config | None = None, version: str | None = None) -> dict[str, Any]:
    """執行主版本分析並寫出報告／圖表／summary。"""
    cfg = cfg or load_config()
    reports_dir = versions.output_dir(cfg, version)
    figure_dir = reports_dir / "figures"
    table_dir = reports_dir / "tables"
    figure_dir.mkdir(parents=True, exist_ok=True)
    table_dir.mkdir(parents=True, exist_ok=True)

    print("[1/8] 建立事件特徵（SURP／籌碼／控制變數）", flush=True)
    events = build_features(cfg)
    feature_dir = cfg.resolve_path("paths.feature_dir")
    feature_dir.mkdir(parents=True, exist_ok=True)
    events.to_parquet(feature_dir / "events.parquet", index=False)

    clean_dir = cfg.resolve_path("paths.clean_dir")
    prices = pd.read_parquet(clean_dir / "daily_prices.parquet")
    master = pd.read_parquet(clean_dir / "security_master.parquet")
    revenue = pd.read_parquet(clean_dir / "monthly_revenue.parquet")
    flows = pd.read_parquet(clean_dir / "institutional_flows.parquet")
    benchmark_path = clean_dir / "benchmark_index.parquet"
    if not benchmark_path.is_file():
        raise RuntimeError(
            "缺少 data/clean/benchmark_index.parquet；請先執行 "
            "`uv run python -m src.ingest.run` 取得 TAIEX 報酬指數"
        )
    benchmark = pd.read_parquet(benchmark_path)
    universe = pd.read_csv(
        cfg.resolve_path("data.universe_file"),
        dtype={"stock_id": "string", "selected_as_of": "string"},
    )

    print("[2/8] 計算 forward return 與月度分組組合", flush=True)
    event_returns = attach_forward_returns(events, prices, cfg, benchmark=benchmark)
    event_returns.to_parquet(feature_dir / "event_returns.parquet", index=False)
    monthly, panel = monthly_portfolios(event_returns, cfg)
    if monthly.empty or "long_short_net" not in monthly:
        raise RuntimeError("樣本不足，無法建立月度多空組合；請檢查資料與 min_names 設定")
    monthly.to_parquet(feature_dir / "monthly_portfolios.parquet", index=False)
    universe_stats, q5_contributions = build_universe_tables(
        cfg, universe, master, prices, revenue, flows, panel, reports_dir
    )
    universe_stats.to_parquet(feature_dir / "universe_stats.parquet", index=False)
    q5_contributions.to_parquet(feature_dir / "q5_contributions.parquet", index=False)
    concentration = concentration_table(q5_contributions, universe)

    print("[3/8] 績效與 IC", flush=True)
    performance = {
        "long_short_net": performance_stats(monthly["long_short_net"]),
        "long_short_gross": performance_stats(monthly["long_short_gross"]),
        "long_short_net_50": performance_stats(monthly["long_short_net_50"]),
        "long_short_gross_50": performance_stats(monthly["long_short_gross_50"]),
        "q5_net": performance_stats(monthly["q5_net"]),
        "q5_gross": performance_stats(monthly["q5_gross"]),
        "universe_net": performance_stats(monthly["universe_net"]),
        "q5_excess_net": performance_stats(monthly["q5_excess_net"]),
    }
    if "benchmark_return" in monthly.columns:
        performance["benchmark"] = performance_stats(monthly["benchmark_return"])
        performance["q5_excess_taiex_net"] = performance_stats(monthly["q5_excess_taiex_net"])
    ic_series = cross_sectional_ic(
        panel,
        factor="surp",
        forward_return="gross_return",
        period="revenue_month",
        method="pearson",
        min_names=int(cfg.get("research.min_names_per_month", 20)),
    )
    rank_ic_series = cross_sectional_ic(
        panel,
        factor="surp",
        forward_return="gross_return",
        period="revenue_month",
        method="spearman",
        min_names=int(cfg.get("research.min_names_per_month", 20)),
    )
    ic_summary_main = ic_summary(ic_series)
    rank_ic_summary = ic_summary(rank_ic_series)
    ic_stats = ic_table(
        panel,
        factors=["surp", "foreign_pre20", "trust_pre20", "log_adv60", "momentum_12_1", "reversal_1m", "book_to_price"],
        min_names=int(cfg.get("research.min_names_per_month", 20)),
    )

    print("[4/8] Fama-MacBeth 與雙重排序", flush=True)
    fm_panel = _prepare_regression_panel(panel)
    fm_specs = {
        "SURP only": ["surp"],
        "SURP + controls": [
            "surp",
            "log_adv60",
            "momentum_12_1",
            "reversal_1m",
            "book_to_price",
        ],
        "SURP + chips": ["surp", "foreign_pre20", "trust_pre20"],
        "Full + interactions": [
            "surp",
            "log_adv60",
            "momentum_12_1",
            "reversal_1m",
            "book_to_price",
            "foreign_pre20",
            "trust_pre20",
            "surp_x_foreign",
            "surp_x_trust",
        ],
    }
    fm_tables: list[pd.DataFrame] = []
    fm_raw: dict[str, pd.DataFrame] = {}
    for model, factors in fm_specs.items():
        summary, raw = fama_macbeth(
            fm_panel,
            return_col="gross_return",
            factors=factors,
            period_col="revenue_month",
            min_names=int(cfg.get("research.min_names_per_month", 20)),
            nw_lags=tuple(cfg.get("inference.newey_west_lags", [0, 3, 6])),
        )
        if not summary.empty:
            summary.insert(0, "model", model)
            fm_tables.append(summary)
        fm_raw[model] = raw
    fm_all = pd.concat(fm_tables, ignore_index=True) if fm_tables else pd.DataFrame()

    _, double_foreign = double_sort(
        fm_panel, "surp", "foreign_pre20", min_names=int(cfg.get("research.min_names_per_month", 20))
    )
    _, double_trust = double_sort(
        fm_panel, "surp", "trust_pre20", min_names=int(cfg.get("research.min_names_per_month", 20))
    )

    print("[5/8] 分環境、事件時間與穩健性", flush=True)
    env = environment_table(monthly, cfg)
    event_time = _event_time_paths(panel, prices)
    robustness = robustness_table(cfg, prices=prices, benchmark=benchmark, base_monthly=monthly)
    capacity = capacity_table(cfg, event_returns, base_monthly=monthly)
    multiple = multiple_testing_table(fm_all, robustness)

    print("[6/8] 個股覆盤", flush=True)
    cases = _case_studies(panel, prices, master, cfg, figure_dir)

    print("[7/8] 產生圖表", flush=True)
    figure_paths: list[dict[str, str]] = []
    charts.plot_performance(monthly, figure_dir / "performance.png")
    charts.plot_quintiles(monthly, figure_dir / "quintiles.png")
    charts.plot_ic(ic_series, figure_dir / "ic.png")
    if not event_time.empty:
        charts.plot_event_time(event_time, figure_dir / "event_time.png")
    charts.plot_double_sort(double_foreign, double_trust, figure_dir / "double_sort.png")
    charts.plot_environments(env, figure_dir / "environments.png")
    charts.plot_robustness(robustness, figure_dir / "robustness.png")
    charts.plot_capacity(capacity, figure_dir / "capacity.png")
    for key, (title, relative) in FIGURE_FILES.items():
        path = reports_dir / relative
        if path.is_file():
            figure_paths.append({"key": key, "title": title, "path": relative})

    print("[8/8] 撰寫報告與 summary", flush=True)
    pilot = _pilot_metadata(master, cfg)
    summary = _build_summary(
        cfg=cfg,
        pilot=pilot,
        performance=performance,
        ic_stats=ic_stats,
        ic_series=ic_series,
        rank_ic_series=rank_ic_series,
        ic_summary_main=ic_summary_main,
        rank_ic_summary=rank_ic_summary,
        fm=fm_all,
        double_foreign=double_foreign,
        double_trust=double_trust,
        env=env,
        robustness=robustness,
        capacity=capacity,
        cases=cases,
        figures=figure_paths,
        monthly=monthly,
    )
    summary["result_version"] = reports_dir.name
    summary["spec_version"] = "v3"
    summary["comparison"] = _comparison_payload(cfg, summary)
    summary["multiple_testing"] = _json_records(multiple)
    summary["concentration"] = _json_clean(concentration)
    _save_tables(
        table_dir,
        {
            "performance": _performance_table(performance),
            "quintiles": _quintile_table(monthly),
            "ic": ic_stats,
            "fama_macbeth": fm_all,
            "environments": env,
            "robustness": robustness,
            "capacity": capacity,
            "multiple_testing": multiple,
            "concentration_stocks": pd.DataFrame(concentration["top_stocks"]),
            "concentration_industries": pd.DataFrame(concentration["top_industries"]),
            "monthly_portfolios": monthly,
        },
    )
    report = _render_report(summary, cfg, master, panel, fm_raw)
    quality_path = reports_dir / "data_quality.md"
    if not quality_path.is_file():
        fallback = versions.version_dir(cfg, versions.output_version(cfg)) / "data_quality.md"
        if fallback.is_file():
            shutil.copyfile(fallback, quality_path)
        else:
            print(
                "WARNING: 此版本沒有 data_quality.md；建議以相同 --version 重跑 ingest",
                flush=True,
            )
    (reports_dir / "research_report.md").write_text(report, encoding="utf-8")
    (reports_dir / "research_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    (reports_dir / "robustness.json").write_text(
        json.dumps(_json_records(robustness), ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    print(
        f"完成：多空淨年化 {_pct(summary['headline']['long_short_net_ann'])}、"
        f"Sharpe {_num(summary['headline']['long_short_sharpe'])}、"
        f"IC {_num(summary['headline']['ic_mean'], 3)} → {reports_dir}",
        flush=True,
    )
    return summary


def _same_stats(stats: dict[str, float], base: dict[str, float]) -> bool:
    """判斷穩健性版本是否與主版本完全相同（無資訊量）。"""
    keys = ("annualized_return", "sharpe", "max_drawdown")
    for key in keys:
        left = stats.get(key)
        right = base.get(key)
        if left is None or right is None or not np.isfinite(left) or not np.isfinite(right):
            return False
        if not np.isclose(float(left), float(right), rtol=0.0, atol=1e-12):
            return False
    return True


def robustness_table(
    cfg: Config,
    *,
    prices: pd.DataFrame,
    benchmark: pd.DataFrame,
    base_monthly: pd.DataFrame,
) -> pd.DataFrame:
    """執行預先登記的 R1–R8；R5 因無公告日標 N/A。"""
    rows: list[dict[str, Any]] = []
    min_adv = float(cfg.require("liquidity.min_adv_twd"))

    def add(version: str, label: str, status: str, stats: dict[str, float], note: str) -> None:
        rows.append(
            {
                "version": version,
                "label": label,
                "status": status,
                "ann_return": stats.get("annualized_return", np.nan),
                "sharpe": stats.get("sharpe", np.nan),
                "max_drawdown": stats.get("max_drawdown", np.nan),
                "hit_rate": stats.get("hit_rate", np.nan),
                "t_stat": stats.get("t_stat", np.nan),
                "note": note,
            }
        )

    base_stats = performance_stats(base_monthly["long_short_net_50"])
    add(
        "主版本",
        "保守公告日、持有至下次再平衡日開盤、1/99 縮尾",
        "ok",
        base_stats,
        "SPEC v3 主版本（pilot 採保守公告日；多空 50/50）",
    )
    add("R5", "使用實際公告日進場", "skipped", {}, "資料源無逐檔公告日；N/A（Q26）")

    variants = [
        ("R1", "預期值改 12 個月 YoY 平均", {"surp.expectation_months": 12}, None),
        ("R2", "累計營收 YoY 取代單月", {"surp.revenue_basis": "cumulative"}, None),
        (
            "R3",
            "1–2 月合併計算 YoY（11 期網格）",
            {
                "surp.combine_jan_feb": True,
                "surp.yoy_lag_months": 11,
                "surp.sigma_window": 11,
                "research.periods_per_year": 11,
            },
            None,
        ),
        ("R4", "σ 計算排除 1–2 月", {"surp.sigma_exclude_jan_feb": True}, None),
        ("R6", "持有期改 60 個交易日（重疊）", {}, 60),
        (
            "R7",
            "流動性門檻加倍",
            {"liquidity.min_adv_twd": min_adv * 2.0},
            None,
        ),
        ("R8", "縮尾改 5%／95%", {"surp.winsor_quantiles": [0.05, 0.95]}, None),
    ]
    for version, label, overrides, holding in variants:
        try:
            variant_cfg = cfg.with_overrides(overrides)
            events = build_features(variant_cfg)
            returns = attach_forward_returns(
                events, prices, variant_cfg, holding_days=holding, benchmark=benchmark
            )
            monthly, _ = monthly_portfolios(returns, variant_cfg)
            if monthly.empty or "long_short_net_50" not in monthly:
                raise RuntimeError("樣本不足")
            periods = int(variant_cfg.get("research.periods_per_year", 12))
            stats = performance_stats(
                monthly["long_short_net_50"], periods_per_year=periods
            )
            if _same_stats(stats, base_stats):
                add(version, label, "same", stats, "與主版本完全相同（無資訊量）")
            else:
                add(version, label, "ok", stats, "")
        except Exception as exc:  # noqa: BLE001 - 單一版本失敗不應中斷主報告
            add(version, label, "failed", {}, str(exc))
    return pd.DataFrame(rows)


def capacity_table(
    cfg: Config, event_returns: pd.DataFrame, base_monthly: pd.DataFrame | None = None
) -> pd.DataFrame:
    """不同 AUM 下的淨績效（部位上限與成本隨規模變化）。"""
    rows: list[dict[str, float]] = []
    for aum in (100_000_000, 500_000_000, 1_000_000_000, 5_000_000_000):
        variant = cfg.with_overrides({"research.portfolio_value_twd": aum})
        if aum == 100_000_000 and base_monthly is not None:
            monthly = base_monthly
        else:
            monthly, _ = monthly_portfolios(event_returns, variant)
        if monthly.empty or "long_short_net_50" not in monthly:
            continue
        stats = performance_stats(monthly["long_short_net_50"])
        rows.append(
            {
                "portfolio_value_twd": float(aum),
                "ann_return": stats["annualized_return"],
                "sharpe": stats["sharpe"],
                "max_drawdown": stats["max_drawdown"],
                "avg_invested": float(monthly.get("q5_invested", pd.Series(dtype=float)).mean()),
            }
        )
    return pd.DataFrame(rows)


def _prepare_regression_panel(panel: pd.DataFrame) -> pd.DataFrame:
    frame = panel.copy()
    for column in ("foreign_pre20", "trust_pre20", "adv60_twd"):
        if column in frame:
            frame[column] = frame[column].clip(
                frame[column].quantile(0.01), frame[column].quantile(0.99)
            )
    frame["surp_x_foreign"] = frame["surp"] * frame["foreign_pre20"]
    frame["surp_x_trust"] = frame["surp"] * frame["trust_pre20"]
    return frame


def _event_time_paths(panel: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    calendar = trading_days_from_prices(prices)
    price_data = prices.assign(date=pd.to_datetime(prices["date"]).dt.normalize())
    close = (
        price_data.pivot_table(index="date", columns="stock_id", values="close_adj", aggfunc="last")
        .reindex(calendar)
    )
    offsets = np.arange(-20, 41)
    buckets: dict[int, list[np.ndarray]] = {group: [] for group in range(1, 6)}
    columns = {stock: index for index, stock in enumerate(close.columns)}
    values = close.to_numpy(dtype=float)
    for row in panel.itertuples(index=False):
        if pd.isna(row.group):
            continue
        position = int(row.entry_position)
        if position < 21 or position + 40 >= len(close):
            continue
        column = columns.get(str(row.stock_id))
        if column is None or not np.isfinite(row.gross_return):
            continue
        base = values[position - 1, column]
        if not np.isfinite(base) or base <= 0:
            continue
        path = values[position + offsets, column] / base - 1.0
        if np.isnan(path).any():
            continue
        buckets[int(row.group)].append(path)
    average = {
        f"q{group}": np.mean(np.vstack(paths), axis=0)
        for group, paths in buckets.items()
        if paths
    }
    return pd.DataFrame(average, index=offsets) if average else pd.DataFrame()


def _case_studies(
    panel: pd.DataFrame,
    prices: pd.DataFrame,
    master: pd.DataFrame,
    cfg: Config,
    figure_dir: Path,
) -> list[dict[str, Any]]:
    sample = cfg.get("sample")
    candidates = panel.loc[
        (panel["revenue_month"] >= pd.Timestamp(sample["out_sample_start"]))
        & (panel["revenue_month"] <= pd.Timestamp(sample["out_sample_end"]))
        & (panel["group"] == 5)
        & panel["gross_return"].notna()
        & (panel["gross_return"] > -0.9)
        & (panel["gross_return"] < 2.0)
    ].copy()
    if candidates.empty:
        return []
    winner = candidates.loc[candidates["gross_return"].idxmax()]
    loser = candidates.loc[candidates["gross_return"].idxmin()]
    name_map = master.set_index("stock_id")["name"].to_dict()
    calendar = trading_days_from_prices(prices)
    price_data = prices.assign(date=pd.to_datetime(prices["date"]).dt.normalize())
    cases: list[dict[str, Any]] = []
    portfolio_value = float(cfg.require("research.portfolio_value_twd"))
    for label, row, is_winner in (("winner", winner, True), ("loser", loser, False)):
        entry_position = int(row["entry_position"])
        exit_position = int(row["exit_position"])
        start = max(0, entry_position - 60)
        end = min(len(calendar) - 1, exit_position + 20)
        stock_prices = price_data.loc[
            (price_data["stock_id"] == row["stock_id"])
            & (price_data["date"] >= calendar[start])
            & (price_data["date"] <= calendar[end])
        ].sort_values("date")
        history = panel.loc[panel["stock_id"] == row["stock_id"]].sort_values("revenue_month")
        revenue_history = history.loc[history["revenue_month"] <= row["revenue_month"]].tail(24)
        notional = min(portfolio_value / max(int(row.get("n", 20)), 1), 0.05 * float(row["adv60_twd"]))
        entry_cost = trade_cost(notional, is_buy=True, adv_twd=float(row["adv60_twd"]), cfg=cfg)
        exit_value = notional * (1.0 + float(row["gross_return"]))
        exit_cost = trade_cost(exit_value, is_buy=False, adv_twd=float(row["adv60_twd"]), cfg=cfg)
        net_return = float(row["gross_return"]) - (entry_cost + exit_cost) / notional if notional > 0 else np.nan

        case: dict[str, Any] = {
            "label": label,
            "winner": is_winner,
            "stock_id": str(row["stock_id"]),
            "name": str(name_map.get(row["stock_id"], "")),
            "revenue_month": pd.Timestamp(row["revenue_month"]).strftime("%Y-%m"),
            "entry_date": pd.Timestamp(row["entry_date"]).strftime("%Y-%m-%d"),
            "exit_date": pd.Timestamp(row["exit_date"]).strftime("%Y-%m-%d"),
            "entry_price": float(row["entry_price"]),
            "exit_price": float(row["exit_price"]),
            "gross_return": float(row["gross_return"]),
            "net_return": net_return,
            "surp": float(row["surp"]),
            "yoy": float(row["yoy"]),
            "expected_yoy": float(row["expected_yoy"]),
            "foreign_pre20": float(row["foreign_pre20"]) if pd.notna(row["foreign_pre20"]) else None,
            "trust_pre20": float(row["trust_pre20"]) if pd.notna(row["trust_pre20"]) else None,
            "adv60_twd": float(row["adv60_twd"]),
            "chart": f"figures/case_{label}.png",
        }
        charts.plot_case(case, stock_prices, revenue_history, figure_dir / f"case_{label}.png")
        cases.append(case)
    return cases


def _pilot_metadata(master: pd.DataFrame, cfg: Config) -> dict[str, Any]:
    policy = str(cfg.get("backtest.holding_policy", "fixed"))
    if policy == "next_rebalance":
        holding_label = "持有至下次再平衡日開盤"
        holding_days = None
    else:
        holding_days = int(cfg.require("backtest.holding_days"))
        holding_label = f"固定持有 {holding_days} 個交易日"
    return {
        "universe": int(master["stock_id"].nunique()),
        "current": int(master["delisting_date"].isna().sum()),
        "delisted": int(master["delisting_date"].notna().sum()),
        "data_start": str(master["listing_date"].min().date()),
        "data_end": str(cfg.get("sample.out_sample_end")),
        "data_source": "FinMind API v4（免費層）",
        "announcement_policy": "conservative",
        "entry_rule": "次月 11 日（或之後第一個交易日）開盤",
        "holding_policy": policy,
        "holding_days": holding_days,
        "holding_label": holding_label,
        "benchmark": "TAIEX 報酬指數（FinMind TaiwanStockTotalReturnIndex，close-to-close）",
        "portfolio_value_twd": float(cfg.require("research.portfolio_value_twd")),
        "cost_model": "手續費 0.1425%×0.6（最低 20 元）＋證交稅 0.3%＋ADV 分級滑價",
    }


def _build_summary(
    *,
    cfg: Config,
    pilot: dict[str, Any],
    performance: dict[str, dict[str, float]],
    ic_stats: pd.DataFrame,
    ic_series: pd.Series,
    rank_ic_series: pd.Series,
    ic_summary_main: dict[str, float],
    rank_ic_summary: dict[str, float],
    fm: pd.DataFrame,
    double_foreign: pd.DataFrame,
    double_trust: pd.DataFrame,
    env: pd.DataFrame,
    robustness: pd.DataFrame,
    capacity: pd.DataFrame,
    cases: list[dict[str, Any]],
    figures: list[dict[str, str]],
    monthly: pd.DataFrame,
) -> dict[str, Any]:
    out_sharpe = _lookup_stat(env, "樣本外 2020–2024", "long_short_net_50", "sharpe")
    has_benchmark = (
        "benchmark_return" in monthly.columns and monthly["benchmark_return"].notna().any()
    )
    if has_benchmark:
        q5_regression = alpha_beta(monthly["q5_net"], monthly["benchmark_return"])
        q5_universe_regression = alpha_beta(monthly["q5_net"], monthly["universe_net"])
    else:
        q5_regression = alpha_beta(monthly["q5_net"], monthly["universe_net"])
        q5_universe_regression = q5_regression
    headline = {
        "long_short_net_ann": performance["long_short_net_50"]["annualized_return"],
        "long_short_net_total": performance["long_short_net_50"]["total_return"],
        "long_short_net_100_ann": performance["long_short_net"]["annualized_return"],
        "long_short_sharpe": performance["long_short_net_50"]["sharpe"],
        "long_short_max_dd": performance["long_short_net_50"]["max_drawdown"],
        "long_short_hit": performance["long_short_net_50"]["hit_rate"],
        "long_short_gross_ann": performance["long_short_gross_50"]["annualized_return"],
        "cost_drag_ann": performance["long_short_gross_50"]["annualized_return"]
        - performance["long_short_net_50"]["annualized_return"],
        "q5_net_ann": performance["q5_net"]["annualized_return"],
        "q5_excess_ann": performance["q5_excess_net"]["annualized_return"],
        "q5_excess_taiex_ann": performance.get("q5_excess_taiex_net", {}).get(
            "annualized_return", np.nan
        ),
        "benchmark_ann": performance.get("benchmark", {}).get("annualized_return", np.nan),
        "q5_alpha_ann": q5_regression["alpha_annual"],
        "q5_alpha_t": q5_regression["alpha_t"],
        "q5_beta": q5_regression["beta"],
        "q5_alpha_vs_universe_ann": q5_universe_regression["alpha_annual"],
        "q5_alpha_vs_universe_t": q5_universe_regression["alpha_t"],
        "q5_beta_vs_universe": q5_universe_regression["beta"],
        "universe_ann": performance["universe_net"]["annualized_return"],
        "out_sample_sharpe": out_sharpe,
        "ic_mean": ic_summary_main.get("ic_mean", np.nan),
        "icir": ic_summary_main.get("icir", np.nan),
        "rank_ic_mean": rank_ic_summary.get("ic_mean", np.nan),
        "n_months": int(len(monthly)),
    }
    summary: dict[str, Any] = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "pilot": pilot,
        "headline": headline,
        "performance": performance,
        "ic": {
            "series": _series_records(ic_series, "ic"),
            "rank_series": _series_records(rank_ic_series, "rank_ic"),
            "summary": ic_summary_main,
            "rank_summary": rank_ic_summary,
            "table": _json_records(ic_stats),
        },
        "quintiles": _quintile_table(monthly).to_dict(orient="records"),
        "fama_macbeth": _json_records(fm),
        "double_sort": {
            "foreign": _matrix_payload(double_foreign),
            "trust": _matrix_payload(double_trust),
        },
        "environments": _json_records(env),
        "robustness": _json_records(robustness),
        "capacity": _json_records(capacity),
        "cases": cases,
        "figures": figures,
        "caveats": [
            "Pilot 宇宙：84 檔現行 TWSE + 13 檔歷史下市股，並非完整上市櫃宇宙。",
            "樣本以 2026 年市值／產業與現行清單挑選，再回測 2013–2024，存在選擇與前視偏誤；不可視為全市場證據。",
            "樣本偏大型股，成本與容量結果可能優於完整小型股宇宙。",
            "資料源無逐檔實際公告日，主版本採保守次月 11 日進場。",
            "上市日／下市日以第一筆／最後一筆行情日近似。",
            "滑價以 60 日 ADV 分級替代歷史市值分級（免費資料無可靠歷史市值）。",
            "主版本持有至下次再平衡日開盤，相鄰 cohort 不重疊；最後一個 cohort 因缺下一次再平衡日不評價。",
            "基準為 TAIEX 報酬指數（FinMind TaiwanStockTotalReturnIndex）；"
            "組合為 open-to-open，基準為 close-to-close，存在少許日內 alignment 差異。",
            "樣本等權基準保留作對照，但 alpha／beta 主口徑改以 TAIEX 報酬指數計算。",
            "橫斷面縮尾使用當月全體樣本，月初公告者可能有輕微前視（Q21）。",
            "持有窗若含 >11% 的還原價單日跳空，該事件剔除，避免未處理企業行動扭曲報酬。",
            "多空結果假設可放空且可借券；台股放空限制多，純多 Q5 較接近可執行版本。",
            "R3 已以 11 期網格實作；R5 因無逐檔公告日標 N/A；R7 為流動性門檻加倍。",
            "個股覆盤僅根據量化資料，未引入新聞或法說會文字。",
        ],
    }
    return _json_clean(summary)


def _comparison_payload(cfg: Config, summary: dict[str, Any]) -> dict[str, Any] | None:
    """載入 pilot_v0，產生方法修正前後的關鍵指標對照。"""
    current_version = str(summary.get("result_version", ""))
    if not current_version or current_version == "pilot_v0":
        return None
    previous_path = versions.base_dir(cfg) / "pilot_v0" / "research_summary.json"
    if not previous_path.is_file():
        return None
    try:
        previous = json.loads(previous_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None

    keys = (
        "n_months",
        "long_short_net_ann",
        "long_short_sharpe",
        "q5_net_ann",
        "q5_excess_ann",
        "q5_excess_taiex_ann",
        "q5_alpha_ann",
        "q5_alpha_t",
        "q5_alpha_vs_universe_ann",
        "q5_alpha_vs_universe_t",
        "benchmark_ann",
    )

    def snapshot(payload: dict[str, Any]) -> dict[str, Any]:
        headline = payload.get("headline") or {}
        pilot = payload.get("pilot") or {}
        holding = pilot.get("holding_label")
        if not holding and pilot.get("holding_days") is not None:
            holding = f"固定持有 {pilot['holding_days']} 個交易日"
        return {
            "version": payload.get("result_version", "—"),
            "holding": holding or "—",
            "benchmark": pilot.get("benchmark", "樣本等權"),
            **{key: headline.get(key) for key in keys},
        }

    return {"previous": snapshot(previous), "current": snapshot(summary)}


def _render_report(
    summary: dict[str, Any],
    cfg: Config,
    master: pd.DataFrame,
    panel: pd.DataFrame,
    fm_raw: dict[str, pd.DataFrame],
) -> str:
    h = summary["headline"]
    pilot = summary["pilot"]
    perf = summary["performance"]
    ic = summary["ic"]["summary"]
    rank_ic = summary["ic"]["rank_summary"]
    tables = {item["period"]: item for item in summary["environments"] if item["series"] == "long_short_net_50"}
    lines: list[str] = [
        "# 台股月營收驚喜 × 法人籌碼｜Pilot 研究報告",
        "",
        f"產生時間：{summary['generated_at']}　｜　結果版本：{summary.get('result_version', '—')}"
        f"（spec {summary.get('spec_version', '—')}）　｜　資料源：{pilot['data_source']}　｜　"
        f"宇宙：{pilot['universe']} 檔（{pilot['current']} 現行 + {pilot['delisted']} 下市）",
        "",
        "> **這是 pilot，不是最終論文。** "
        f"樣本為固定 {pilot['universe']} 檔 TWSE 股票（含 {pilot['delisted']} 檔下市股），"
        "資料源沒有逐檔實際公告日，因此採 SPEC 允許的保守進場（次月 11 日）。"
        "結果用來驗證管線與呈現方法，不應外推為完整台股結論。",
        "",
        "## 摘要",
        "",
        f"- **多空淨報酬（50/50，年化）**：{_pct(h['long_short_net_ann'])}，"
        f"Sharpe {_num(h['long_short_sharpe'])}，最大回撤 {_pct(h['long_short_max_dd'])}，"
        f"勝率 {_pct(h['long_short_hit'], 0, signed=False)}。",
        f"- **多空毛報酬（50/50，年化）**：{_pct(h['long_short_gross_ann'])}；"
        f"交易成本拖累約 {_pct(abs(h['cost_drag_ann']), signed=False)}／年。"
        f"100/100 口徑的淨年化為 {_pct(h['long_short_net_100_ann'])}。",
        f"- **多頭 Q5 淨報酬（年化）**：{_pct(h['q5_net_ann'])}；"
        f"相對 TAIEX 報酬指數超額 {_pct(h['q5_excess_taiex_ann'])}，"
        f"相對樣本等權超額 {_pct(h['q5_excess_ann'])}。",
        f"- **Q5 對 TAIEX alpha**：{_pct(h['q5_alpha_ann'])}"
        f"（t = {_num(h['q5_alpha_t'])}，beta {_num(h['q5_beta'])}）；"
        f"對樣本等權 alpha {_pct(h['q5_alpha_vs_universe_ann'])}"
        f"（t = {_num(h['q5_alpha_vs_universe_t'])}）。",
        f"- **IC**：均值 {_num(h['ic_mean'], 3)}、ICIR {_num(h['icir'])}；Rank IC 均值 {_num(h['rank_ic_mean'], 3)}。",
        f"- **樣本外（2020–2024）多空 Sharpe**：{_num(h['out_sample_sharpe'])}。",
        "",
    ]
    verdict = (
        "在扣成本後，pilot 樣本仍呈現正向多空價差，但需注意樣本選擇與公告日近似，不能視為最終證據。"
        if _finite(h["long_short_net_ann"]) and h["long_short_net_ann"] > 0
        else "在扣成本後，pilot 樣本未呈現穩定的正向多空價差；這本身是有價值的負面結果，需在完整宇宙重驗。"
    )
    lines += [f"**初步判讀：** {verdict}", "", "## 資料與方法", ""]
    comparison = summary.get("comparison")
    if comparison:
        before = comparison["previous"]
        after = comparison["current"]

        def with_t(value: Any, t_value: Any) -> str:
            if not _finite(value):
                return "—"
            return f"{_pct(value)}（t {_num(t_value)}）"

        lines = lines[:-2] + [
            "## 與 Pilot v0 比較",
            "",
            "同一 97 檔宇宙、相同訊號與成本模型；主要差異是持有期與 alpha 基準。",
            "",
            _markdown_table(
                ["指標", "pilot_v0", str(after["version"])],
                [
                    ["持有方式", before["holding"], after["holding"]],
                    ["基準", before["benchmark"], after["benchmark"]],
                    ["月數", str(int(before["n_months"])), str(int(after["n_months"]))],
                    ["多空淨年化", _pct(before["long_short_net_ann"]), _pct(after["long_short_net_ann"])],
                    ["多空 Sharpe", _num(before["long_short_sharpe"]), _num(after["long_short_sharpe"])],
                    ["Q5 淨年化", _pct(before["q5_net_ann"]), _pct(after["q5_net_ann"])],
                    [
                        "Q5 超額 vs 樣本等權",
                        _pct(before["q5_excess_ann"]),
                        _pct(after["q5_excess_ann"]),
                    ],
                    [
                        "Q5 超額 vs TAIEX",
                        _pct(before["q5_excess_taiex_ann"]),
                        _pct(after["q5_excess_taiex_ann"]),
                    ],
                    [
                        "Q5 alpha vs 樣本等權",
                        with_t(before["q5_alpha_ann"], before["q5_alpha_t"]),
                        with_t(after["q5_alpha_vs_universe_ann"], after["q5_alpha_vs_universe_t"]),
                    ],
                    [
                        "Q5 alpha vs TAIEX",
                        "—",
                        with_t(after["q5_alpha_ann"], after["q5_alpha_t"]),
                    ],
                ],
            ),
            "",
            "方法修正後，Q5 的報酬有相當比例由市場 beta 解釋；"
            "與 pilot_v0 的差異主要來自基準由樣本等權改為 TAIEX，以及持有期改為非重疊。",
            "",
            "## 資料與方法",
            "",
        ]
    lines += [
        f"**可執行性：** 純多 Q5 扣成本後年化 {_pct(h['q5_net_ann'])}；"
        f"相對 TAIEX 報酬指數超額 {_pct(h['q5_excess_taiex_ann'])}、"
        f"alpha {_pct(h['q5_alpha_ann'])}（t = {_num(h['q5_alpha_t'])}）；"
        f"相對樣本等權超額 {_pct(h['q5_excess_ann'])}、"
        f"alpha {_pct(h['q5_alpha_vs_universe_ann'])}（t = {_num(h['q5_alpha_vs_universe_t'])}）。"
        "Q5 的報酬大部分可由市場 beta 解釋，對 TAIEX 沒有明顯 alpha；"
        "多空價差在 50/50、兩腿完整成本下也不穩定，且台股放空與借券限制多。",
        "",
    ]
    lines += [
        f"- 宇宙：固定清單 `config/pilot_universe.csv`，{pilot['universe']} 檔；"
        f"含 {pilot['delisted']} 檔歷史下市股，降低部分生存者偏誤。",
        "- 樣本：2013-01 至 2024-12；樣本內 2013–2019、樣本外 2020–2024。",
        f"- 進場：{pilot['entry_rule']}；{pilot['holding_label']}。",
        "- 多空口徑：Q5 − Q1，兩腿各 50% 資本（gross exposure 100%）；另列 100/100 口徑供比較。",
        "- 訊號：單月營收 YoY、過去 3 月期望值、12 月 σ（σ floor 10%）、每月 1%／99% 縮尾。",
        "- 控制變數：log ADV60、12-1 動能、1 個月反轉、B/P（PBR 倒數）。",
        "- 籌碼：外資、投信分開；公告前 20 日／5 日買超佔成交量比、進場日 post1。",
        f"- 組合：等權，單檔 ≤ 5% ADV；AUM {pilot['portfolio_value_twd'] / 1e6:.0f}M；{pilot['cost_model']}。",
        "- 資料清理：持有窗若出現 >11% 的還原價單日跳空（多為未處理減資／企業行動），該事件剔除。",
        "",
        "## 績效",
        "",
        _markdown_table(
            ["策略", "年化", "波動", "Sharpe", "最大回撤", "勝率", "月數"],
            [
                [
                    label,
                    _pct(perf[key]["annualized_return"]),
                    _pct(perf[key]["annualized_vol"], signed=False),
                    _num(perf[key]["sharpe"]),
                    _pct(perf[key]["max_drawdown"]),
                    _pct(perf[key]["hit_rate"], 0, signed=False),
                    str(int(perf[key]["n_months"])),
                ]
                for label, key in (
                    ("多空淨（50/50）", "long_short_net_50"),
                    ("多空毛（50/50）", "long_short_gross_50"),
                    ("多空淨（100/100）", "long_short_net"),
                    ("Q5 淨", "q5_net"),
                    ("Q5 超額 vs TAIEX", "q5_excess_taiex_net"),
                    ("TAIEX 報酬指數", "benchmark"),
                    ("Q5 超額 vs 樣本等權", "q5_excess_net"),
                    ("樣本等權", "universe_net"),
                )
            ],
        ),
        "",
        "![累積報酬](figures/performance.png)",
        "",
        "## 分組與 IC",
        "",
        "![五分組](figures/quintiles.png)",
        "",
        _markdown_table(
            ["分組", "月均淨報酬", "年化", "Sharpe"],
            [
                [
                    row["quintile"],
                    _pct(row["avg_month"]),
                    _pct(row["annualized_return"]),
                    _num(row["sharpe"]),
                ]
                for row in summary["quintiles"]
            ],
        ),
        "",
        "![IC](figures/ic.png)",
        "",
        f"IC 均值 {_num(ic.get('ic_mean'), 3)}、IC 標準差 {_num(ic.get('ic_std'), 3)}、"
        f"ICIR {_num(ic.get('icir'))}、正比率 {_pct(ic.get('positive_rate'), 0, signed=False)}；"
        f"Rank IC 均值 {_num(rank_ic.get('ic_mean'), 3)}。",
        "",
        "## Fama-MacBeth",
        "",
        "月頻橫斷面迴歸；因子每月標準化，報酬每月 1%／99% 縮尾。t 值使用 Newey-West。",
        "",
    ]
    fm = pd.DataFrame(summary["fama_macbeth"])
    if not fm.empty:
        lines.append(
            _markdown_table(
                ["模型", "變數", "係數", "t(0)", "t(3)", "t(6)"],
                [
                    [
                        row["model"],
                        row["variable"],
                        _num(row["mean"], 4),
                        _num(row.get("t_lag0")),
                        _num(row.get("t_lag3")),
                        _num(row.get("t_lag6")),
                    ]
                    for row in fm.to_dict(orient="records")
                    if row["variable"] in {"surp", "foreign_pre20", "trust_pre20", "surp_x_foreign", "surp_x_trust"}
                ],
            )
        )
        lines.append("")
    lines += [
        "## 法人籌碼增量",
        "",
        "3×3 雙重排序（SURP × 公告前 20 日買超）；數值為月均毛報酬。",
        "",
        "![雙重排序](figures/double_sort.png)",
        "",
        "詳細迴歸與雙重排序表見 `reports/tables/`。",
        "",
        "## 事件時間",
        "",
        "![事件時間](figures/event_time.png)",
        "",
        "## 分環境",
        "",
        _markdown_table(
            ["期間", "年化（多空 50/50 淨）", "Sharpe", "最大回撤", "月數"],
            [
                [
                    period,
                    _pct(row["ann_return"]),
                    _num(row["sharpe"]),
                    _pct(row["max_drawdown"]),
                    str(int(row["n_months"])),
                ]
                for period, row in tables.items()
            ],
        ),
        "",
        "![分環境](figures/environments.png)",
        "",
        "## 穩健性（R1–R8）",
        "",
        _markdown_table(
            ["版本", "內容", "狀態", "年化", "Sharpe", "備註"],
            [
                [
                    row["version"],
                    row["label"],
                    row["status"],
                    _pct(row.get("ann_return")),
                    _num(row.get("sharpe")),
                    row.get("note") or "—",
                ]
                for row in summary["robustness"]
            ],
        ),
        "",
        "![穩健性](figures/robustness.png)",
        "",
        "## 多重檢定（Holm／BH）",
        "",
        "p 值以常態近似計算；Holm 與 BH 分別在 factor／robustness 家族內校正。",
        "",
        _markdown_table(
            ["家族", "檢定", "估計值", "t", "p", "Holm p", "BH p", "Holm 顯著", "BH 顯著"],
            [
                [
                    row["family"],
                    row["test"],
                    (
                        _pct(row.get("estimate"))
                        if row.get("estimate_type") == "annualized_return"
                        else _num(row.get("estimate"), 4)
                    ),
                    _num(row.get("t_stat")),
                    f"{float(row['p_value']):.3f}" if _finite(row.get("p_value")) else "—",
                    f"{float(row['holm_p']):.3f}" if _finite(row.get("holm_p")) else "—",
                    f"{float(row['bh_p']):.3f}" if _finite(row.get("bh_p")) else "—",
                    "是" if row.get("holm_significant") else "—",
                    "是" if row.get("bh_significant") else "—",
                ]
                for row in summary.get("multiple_testing", [])
            ],
        ),
        "",
        "## Q5 集中度",
        "",
        (
            f"Q5 毛貢獻前 5 大個股占正貢獻 "
            f"{_pct(summary['concentration'].get('top5_positive_share'), 0, signed=False)}；"
            f"前 5 大絕對貢獻占總絕對貢獻 "
            f"{_pct(summary['concentration'].get('top5_abs_share'), 0, signed=False)}；"
            f"絕對貢獻 HHI {float(summary['concentration'].get('hhi_abs', float('nan'))):.3f}；"
            f"月內最大個股絕對貢獻占比平均 "
            f"{_pct(summary['concentration'].get('avg_max_stock_share'), 0, signed=False)}。"
            if summary.get("concentration")
            else "集中度資料不足。"
        ),
        "",
        _markdown_table(
            ["個股", "產業", "累計貢獻", "絕對貢獻占比"],
            [
                [
                    f"{row['stock_id']} {row.get('name', '')}",
                    row.get("industry", "—"),
                    _pct(row.get("contribution")),
                    _pct(row.get("abs_share"), 0, signed=False),
                ]
                for row in (summary.get("concentration") or {}).get("top_stocks", [])[:5]
            ],
        ),
        "",
        _markdown_table(
            ["產業", "累計貢獻", "絕對貢獻占比"],
            [
                [
                    row.get("industry", "—"),
                    _pct(row.get("contribution")),
                    _pct(row.get("abs_share"), 0, signed=False),
                ]
                for row in (summary.get("concentration") or {}).get("top_industries", [])[:5]
            ],
        ),
        "",
        "## 容量與成本",
        "",
        _markdown_table(
            ["AUM", "年化", "Sharpe", "最大回撤", "Q5 平均投入"],
            [
                [
                    f"{row['portfolio_value_twd'] / 1e6:.0f}M",
                    _pct(row["ann_return"]),
                    _num(row["sharpe"]),
                    _pct(row["max_drawdown"]),
                    _pct(row.get("avg_invested"), signed=False),
                ]
                for row in summary["capacity"]
            ],
        ),
        "",
        "![容量](figures/capacity.png)",
        "",
        "## 個股覆盤（一勝一敗）",
        "",
    ]
    for case in summary["cases"]:
        lines += [
            f"### {'勝' if case['winner'] else '敗'}：{case['stock_id']} {case['name']}（{case['revenue_month']}）",
            "",
            f"- SURP {case['surp']:+.2f}；YoY {_pct(case['yoy'])}；預期 YoY {_pct(case['expected_yoy'])}。",
            f"- {case['entry_date']} 進場、{case['exit_date']} 出場；毛報酬 {_pct(case['gross_return'])}，"
            f"估算淨報酬 {_pct(case['net_return'])}。",
            f"- 外資 pre20 買超佔成交量 {_pct(case['foreign_pre20'])}；投信 {_pct(case['trust_pre20'])}。",
            "- 覆盤僅能確認量化事實：營收驚喜方向、公告前籌碼與持有期價格。"
            "一次性認列、毛利率、庫存與新聞催化劑需人工查證，本 pilot 不臆測。",
            "",
            f"![{case['stock_id']}]({case['chart']})",
            "",
        ]
    lines += [
        "## 結論",
        "",
        f"1. **SURP 有獨立的橫斷面資訊，但幅度不大。** IC 均值 {_num(h['ic_mean'], 3)}、"
        f"Rank IC {_num(h['rank_ic_mean'], 3)}；控制 log ADV、動能、反轉與 B/P 後，"
        "Fama-MacBeth 係數仍在 5% 水準附近。",
        f"2. **純多 Q5 是可執行性的主要檢驗口徑，但超額報酬主要來自市場 beta。** "
        f"扣成本後年化 {_pct(h['q5_net_ann'])}、"
        f"相對 TAIEX 報酬指數超額 {_pct(h['q5_excess_taiex_ann'])}、"
        f"對 TAIEX alpha {_pct(h['q5_alpha_ann'])}（t = {_num(h['q5_alpha_t'])}）；"
        f"相對樣本等權超額 {_pct(h['q5_excess_ann'])}、"
        f"alpha {_pct(h['q5_alpha_vs_universe_ann'])}。"
        "AUM 放大後投入比例下降，容量是主要限制。",
        f"3. **多空價差在成本後不穩定。** 50/50 淨年化 {_pct(h['long_short_net_ann'])}、"
        f"Sharpe {_num(h['long_short_sharpe'])}；100/100 口徑 {_pct(h['long_short_net_100_ann'])}。"
        "台股放空與借券限制使多空結果更難執行，報告不把它當成可交易結論。",
        "4. **籌碼的增量證據薄弱。** 外資／投信 pre20 與 SURP 交乘項的 t 值約 0.3–1.2，"
        "尚未看到穩定增量；3×3 雙重排序的差異也可能反映市場 beta 與規模。",
        "",
        "## 限制與下一步",
        "",
        "- 這是 **pilot 樣本**，不是完整上市櫃宇宙；最大限制是樣本選擇與下市股覆蓋不完整。",
        "- 樣本以 2026 年市值／產業與現行清單挑選，再回測 2013–2024，存在明顯的選擇與前視偏誤；"
        "結果不應解讀為全市場因子溢酬。",
        "- 樣本偏大型股，成本與容量結果可能優於完整小型股宇宙。",
        "- 資料源無逐檔公告日；若取得可驗證公告日，主版本應改為實際公告日並與保守版並列比較。",
        "- 主版本持有至下次再平衡日開盤，已消除 cohort 重疊；最後一個 cohort 因缺下一次再平衡日不評價。",
        "- 基準為 TAIEX 報酬指數，組合 open-to-open、指數 close-to-close，存在少許日內 alignment 差異。",
        "- 橫斷面縮尾使用當月全體樣本，月初公告者可能間接使用晚公告資訊（Q21），正式版需改為嚴格 PIT。",
        "- 持有窗若含 >11% 的還原價單日跳空，該事件剔除；這會減少少量樣本，但避免未處理企業行動扭曲報酬。",
        "- 多空結果假設可放空與借券；台股放空限制多，可執行性應以 Q5 相對 TAIEX 的 alpha 判斷，目前接近 0。",
        "- 樣本等權基準保留作對照，但不再是 alpha 的唯一基準（Q25）。",
        "- R3 已以 11 期網格實作；R5 因無逐檔公告日標 N/A；R7 為流動性門檻加倍。",
        "- 未使用歷史市值，滑價改以 ADV 分級；成本假設需在正式報告揭露與壓力測試。",
        "- 已加 Holm／BH 校正；更嚴格的推論仍需 bootstrap 或 White reality check。",
        "- 個股覆盤未接入新聞與法說會，不宣稱基本面因果。",
        "",
        "## 附件",
        "",
        "- 資料品質：`reports/data_quality.md`",
        "- 原始表格：`reports/tables/`",
        "- 網站：`uv run python -m src.web.app`，開啟 http://127.0.0.1:8787",
        "",
        "## 重現",
        "",
        "```bash",
        "uv run python -m src.ingest.run",
        "uv run python -m src.signals.build",
        "uv run python -m src.inference.run_main",
        "uv run python -m src.inference.run_robust",
        "```",
        "",
    ]
    return "\n".join(lines)


def _quintile_table(monthly: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for group in range(1, 6):
        column = f"q{group}_net"
        if column not in monthly:
            continue
        stats = performance_stats(monthly[column])
        rows.append(
            {
                "quintile": f"Q{group}",
                "avg_month": stats["avg_month"],
                "annualized_return": stats["annualized_return"],
                "sharpe": stats["sharpe"],
                "max_drawdown": stats["max_drawdown"],
                "n_months": stats["n_months"],
            }
        )
    return pd.DataFrame(rows)


def _performance_table(performance: dict[str, dict[str, float]]) -> pd.DataFrame:
    labels = {
        "long_short_net_50": "多空淨（50/50）",
        "long_short_gross_50": "多空毛（50/50）",
        "long_short_net": "多空淨（100/100）",
        "long_short_gross": "多空毛（100/100）",
        "q5_net": "Q5 淨",
        "q5_gross": "Q5 毛",
        "universe_net": "樣本等權",
        "q5_excess_net": "Q5 超額（樣本等權）",
        "q5_excess_taiex_net": "Q5 超額（TAIEX）",
        "benchmark": "TAIEX 報酬指數",
    }
    rows = []
    for key, label in labels.items():
        stats = performance.get(key, {})
        rows.append({"series": label, **stats})
    return pd.DataFrame(rows)


def _matrix_payload(matrix: pd.DataFrame) -> dict[str, Any]:
    if matrix is None or matrix.empty:
        return {"rows": [], "values": []}
    frame = matrix.copy()
    frame.index = [f"SURP {label}" for label in ["低", "中", "高"][: len(frame)]]
    frame.columns = [f"籌碼 {label}" for label in ["低", "中", "高"][: frame.shape[1]]]
    return {
        "rows": list(frame.index),
        "columns": list(frame.columns),
        "values": frame.to_numpy(dtype=float).tolist(),
    }


def _json_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    if frame is None or frame.empty:
        return []
    return json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))


def _series_records(series: pd.Series, name: str) -> list[dict[str, Any]]:
    frame = series.dropna().rename(name).reset_index()
    frame.columns = ["period", name]
    frame["period"] = frame["period"].astype(str)
    return _json_records(frame)


def _json_clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _json_clean(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_clean(item) for item in value]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if isinstance(value, (np.floating, np.integer)):
        converted = value.item()
        return converted if np.isfinite(converted) else None
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    return value


def _save_tables(directory: Path, tables: dict[str, pd.DataFrame]) -> None:
    for name, frame in tables.items():
        frame.to_csv(directory / f"{name}.csv", index=False)


def _lookup_stat(env: pd.DataFrame, period: str, series: str, column: str) -> float:
    if env.empty:
        return np.nan
    match = env.loc[(env["period"] == period) & (env["series"] == series)]
    if match.empty:
        return np.nan
    return float(match.iloc[0][column])


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def _pct(value: Any, digits: int = 1, signed: bool = True) -> str:
    if value is None or not _finite(value):
        return "—"
    text = f"{float(value) * 100:.{digits}f}%"
    return f"+{text}" if signed and float(value) > 0 else text


def _num(value: Any, digits: int = 2) -> str:
    if value is None or not _finite(value):
        return "—"
    return f"{float(value):+.{digits}f}"


def _finite(value: Any) -> bool:
    try:
        return bool(np.isfinite(float(value)))
    except (TypeError, ValueError):
        return False
