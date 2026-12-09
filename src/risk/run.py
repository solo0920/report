"""執行 reduced Barra-style 風險模型與 Ledoit-Wolf 基準。"""

from __future__ import annotations

import argparse
import json
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT, load_config
from src.obs.runlog import RunLogger
from src.obs.runlog import run as run_log
from src.risk.data import RiskData, apply_gap_mask, load_risk_data
from src.risk.exposures import compute_exposures
from src.risk.model import (
    attribution,
    bias_statistic,
    fit_factor_model,
    ledoit_wolf_cov,
    portfolio_risk,
    risk_contributions,
)


def _clean_dir(value: str | None) -> Path:
    if value:
        return Path(value)
    full = PROJECT_ROOT / "data" / "clean_full"
    return full if (full / "daily_prices.parquet").is_file() else PROJECT_ROOT / "data" / "clean"


def _snapshot_dir(snapshot_id: str) -> Path:
    path = PROJECT_ROOT / "data" / "snapshots" / "clean_full" / snapshot_id
    if not (path / "manifest.json").is_file():
        raise SystemExit(f"找不到 snapshot：{path}")
    return path


def _snapshot_manifest(clean_dir: Path) -> dict[str, Any] | None:
    path = clean_dir / "manifest.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _step(
    logger: RunLogger | None, name: str, stage: str
) -> AbstractContextManager[Any]:
    """有 logger 時建立 step，否則 no-op。"""
    return logger.step(name, stage) if logger is not None else nullcontext()


def _equal_weights(returns: pd.Series, exposures: pd.DataFrame) -> pd.Series:
    stocks = returns.dropna().index.intersection(exposures["stock_id"])
    if len(stocks) == 0:
        return pd.Series(dtype=float)
    return pd.Series(1.0 / len(stocks), index=stocks)


def walk_forward(
    data: RiskData,
    exposures: pd.DataFrame,
    *,
    min_train: int = 36,
    min_obs: int = 30,
    halflife: float = 12.0,
    covariance_shrinkage: float = 0.0,
    common_residual: bool = False,
    random_portfolios: int = 20,
    random_size: int = 30,
) -> dict[str, Any]:
    """擴展窗滾動驗證；每月只用前一個月以前的資料估計。

    - 主要檢定：全市場可用股票的等權組合。
    - 第二檢定：市值加權組合。
    - 壓力檢定：多組隨機等權組合，報告 bias 分布。
    - 基準比較：另用 60 個月完整資料的子集，讓 Barra-style、Ledoit-Wolf
      與歷史等權在同一組股票上比較。
    """
    months = sorted(data.monthly_returns.index)
    all_rows: list[dict[str, Any]] = []
    common_rows: list[dict[str, Any]] = []
    lw_rows: list[dict[str, Any]] = []
    historical_rows: list[dict[str, Any]] = []
    rng = np.random.default_rng(20261209)
    for position, test_month in enumerate(months):
        if position < min_train:
            continue
        train_returns = data.monthly_returns.loc[data.monthly_returns.index < test_month]
        train_exposures = exposures.loc[exposures["date"] < test_month]
        if train_returns.empty or train_exposures.empty:
            continue
        try:
            model = fit_factor_model(
                train_exposures,
                train_returns,
                data.market_cap,
                min_obs=min_obs,
                halflife=halflife,
                lag_exposures=True,
                covariance_shrinkage=covariance_shrinkage,
                common_residual=common_residual,
            )
        except ValueError:
            continue
        prev_month = max(train_exposures["date"])
        latest = train_exposures.loc[train_exposures["date"] == prev_month].set_index("stock_id")
        test_returns = data.monthly_returns.loc[test_month]
        weights = _equal_weights(test_returns, latest.reset_index())
        if weights.empty:
            continue
        realized = float((weights * test_returns.reindex(weights.index)).sum())
        risk = portfolio_risk(weights, latest.loc[weights.index], model.factor_cov, model.specific_var)
        all_rows.append(
            {
                "date": str(test_month),
                "portfolio": "equal",
                "realized": realized,
                "predicted_vol": risk["total_vol"],
                "factor_vol": risk["factor_vol"],
                "specific_vol": risk["specific_vol"],
            }
        )
        cap = data.market_cap.loc[test_month].reindex(weights.index).clip(lower=0).fillna(0.0)
        if cap.sum() > 0:
            cap_weights = cap / cap.sum()
            cap_realized = float((cap_weights * test_returns.reindex(cap_weights.index)).sum())
            cap_risk = portfolio_risk(
                cap_weights, latest.loc[cap_weights.index], model.factor_cov, model.specific_var
            )
            all_rows.append(
                {
                    "date": str(test_month),
                    "portfolio": "cap",
                    "realized": cap_realized,
                    "predicted_vol": cap_risk["total_vol"],
                    "factor_vol": cap_risk["factor_vol"],
                    "specific_vol": cap_risk["specific_vol"],
                }
            )
        if random_portfolios > 0 and len(weights) >= 10:
            pool = weights.index.to_numpy()
            size = min(random_size, len(pool))
            for draw in range(random_portfolios):
                chosen = rng.choice(pool, size=size, replace=False)
                random_weights = pd.Series(1.0 / size, index=chosen)
                random_realized = float(
                    (random_weights * test_returns.reindex(random_weights.index)).sum()
                )
                random_risk = portfolio_risk(
                    random_weights,
                    latest.loc[random_weights.index],
                    model.factor_cov,
                    model.specific_var,
                )
                all_rows.append(
                    {
                        "date": str(test_month),
                        "portfolio": f"random_{draw}",
                        "realized": random_realized,
                        "predicted_vol": random_risk["total_vol"],
                        "factor_vol": random_risk["factor_vol"],
                        "specific_vol": random_risk["specific_vol"],
                    }
                )
        trailing = train_returns.tail(60)
        candidates = trailing.columns.intersection(weights.index)
        common = trailing.loc[:, candidates].dropna(axis=1, how="any").columns
        if len(common) < 10:
            continue
        common_weights = weights.reindex(common).fillna(0.0)
        total = float(common_weights.sum())
        if total <= 0:
            continue
        common_weights = common_weights / total
        common_realized = float(
            (common_weights * test_returns.reindex(common)).sum()
        )
        common_risk = portfolio_risk(
            common_weights, latest.loc[common], model.factor_cov, model.specific_var
        )
        common_rows.append(
            {
                "date": str(test_month),
                "realized": common_realized,
                "predicted_vol": common_risk["total_vol"],
            }
        )
        cov = ledoit_wolf_cov(trailing.loc[:, common])
        values = common_weights.to_numpy(dtype=float)
        lw_vol = float(np.sqrt(values @ cov.to_numpy(dtype=float) @ values))
        if np.isfinite(lw_vol) and lw_vol > 0:
            lw_rows.append(
                {
                    "date": str(test_month),
                    "realized": common_realized,
                    "predicted_vol": lw_vol,
                }
            )
        historical_returns = (
            trailing.loc[:, common] * common_weights.reindex(common).fillna(0.0)
        ).sum(axis=1)
        historical_vol = float(historical_returns.std(ddof=1))
        if np.isfinite(historical_vol) and historical_vol > 0:
            historical_rows.append(
                {
                    "date": str(test_month),
                    "realized": common_realized,
                    "predicted_vol": historical_vol,
                }
            )
    all_frame = pd.DataFrame(all_rows)
    common_frame = pd.DataFrame(common_rows)
    lw_frame = pd.DataFrame(lw_rows)
    historical_frame = pd.DataFrame(historical_rows)
    result: dict[str, Any] = {
        "months": int(all_frame.loc[all_frame["portfolio"] == "equal", "date"].nunique())
        if not all_frame.empty
        else 0,
        "factor": {},
        "factor_common": {},
        "ledoit_wolf": {},
        "historical": {},
    }
    equal_frame = all_frame.loc[all_frame["portfolio"] == "equal"] if not all_frame.empty else all_frame
    if not equal_frame.empty:
        result["factor"] = bias_statistic(
            equal_frame["realized"], equal_frame["predicted_vol"]
        )
    cap_frame = all_frame.loc[all_frame["portfolio"] == "cap"] if not all_frame.empty else all_frame
    if not cap_frame.empty:
        result["factor_cap"] = bias_statistic(
            cap_frame["realized"], cap_frame["predicted_vol"]
        )
    if not common_frame.empty:
        result["factor_common"] = bias_statistic(
            common_frame["realized"], common_frame["predicted_vol"]
        )
    if not lw_frame.empty:
        result["ledoit_wolf"] = bias_statistic(
            lw_frame["realized"], lw_frame["predicted_vol"]
        )
    if not historical_frame.empty:
        result["historical"] = bias_statistic(
            historical_frame["realized"], historical_frame["predicted_vol"]
        )
    if not all_frame.empty:
        result["monthly"] = equal_frame.to_dict("records")
        random_biases = []
        for _, group in all_frame.loc[
            all_frame["portfolio"].str.startswith("random_")
        ].groupby("portfolio"):
            item = bias_statistic(group["realized"], group["predicted_vol"])
            if np.isfinite(item["bias"]):
                random_biases.append(item["bias"])
        if random_biases:
            values = np.asarray(random_biases, dtype=float)
            interval = bias_statistic(
                equal_frame["realized"], equal_frame["predicted_vol"]
            )
            within = float(
                np.mean((values >= interval["lower"]) & (values <= interval["upper"]))
            ) if np.isfinite(interval["lower"]) else float("nan")
            result["random_portfolios"] = {
                "count": int(len(values)),
                "median": float(np.median(values)),
                "p10": float(np.percentile(values, 10)),
                "p90": float(np.percentile(values, 90)),
                "within_interval": within,
            }
    result["periods"] = {}
    for label, start, end in (
        ("2019–2022", "2019-01", "2022-12"),
        ("2023–2024", "2023-01", "2024-12"),
    ):
        subset = equal_frame.loc[
            (equal_frame["date"] >= start) & (equal_frame["date"] <= end)
        ]
        if not subset.empty:
            result["periods"][label] = bias_statistic(
                subset["realized"], subset["predicted_vol"]
            )
    return result

def run(
    clean_dir: Path,
    *,
    start: str,
    end: str,
    output: Path,
    min_obs: int = 30,
    halflife: float = 12.0,
    min_train: int = 36,
    industry_scheme: str = "g7",
    covariance_shrinkage: float = 0.0,
    common_residual: bool = False,
    gap_review: Path | None = None,
    gap_decisions: tuple[str, ...] = ("open", "exclude_data_error"),
    use_shares: bool = True,
    logger: RunLogger | None = None,
) -> dict[str, Any]:
    with _step(logger, "load_data", "risk"):
        data = load_risk_data(clean_dir, start=start, end=end, use_shares=use_shares)
        gap_excluded = (
            apply_gap_mask(data.monthly_returns, gap_review, decisions=gap_decisions)
            if gap_review is not None
            else 0
        )
    with _step(logger, "exposures", "exposure"):
        exposures = compute_exposures(data, industry_scheme=industry_scheme)
        if common_residual:
            exposures["resid_common"] = 1.0
    with _step(logger, "fit_factor_model", "regression"):
        model = fit_factor_model(
            exposures,
            data.monthly_returns,
            data.market_cap,
            min_obs=min_obs,
            halflife=halflife,
            lag_exposures=True,
            covariance_shrinkage=covariance_shrinkage,
            common_residual=common_residual,
        )
    if logger is not None:
        logger.record_step(
            "cross_sectional_regression",
            "regression",
            model.regression_ms,
        )
        logger.record_step(
            "factor_covariance",
            "risk",
            model.covariance_ms,
        )
    with _step(logger, "walk_forward", "validation"):
        validation = walk_forward(
            data,
            exposures,
            min_train=min_train,
            min_obs=min_obs,
            halflife=halflife,
            covariance_shrinkage=covariance_shrinkage,
            common_residual=common_residual,
        )
    output.mkdir(parents=True, exist_ok=True)
    model.factor_returns.to_csv(output / "factor_returns.csv")
    model.factor_cov.to_csv(output / "factor_cov.csv")
    latest_exposures = exposures.loc[exposures["date"] == exposures["date"].max()].set_index("stock_id")
    latest_exposures.to_csv(output / "latest_exposures.csv")
    attribution_frame = pd.Series(dtype=float)
    attribution_month = model.factor_returns.index[-1]
    # 因子報酬對應的是前一個月底的曝露，不是當月底。
    latest = exposures.loc[exposures["date"] == attribution_month - 1].set_index("stock_id")
    weights = _equal_weights(data.monthly_returns.loc[attribution_month], latest.reset_index())
    attribution_actual = float("nan")
    attribution_diff = float("nan")
    risk_share = pd.Series(dtype=float)
    if not weights.empty:
        specific = model.specific_returns.loc[attribution_month]
        inter = weights.index.intersection(specific.dropna().index)
        attribution_weights = weights.reindex(inter).dropna()
        total_weight = float(attribution_weights.sum())
        if total_weight > 0:
            attribution_weights = attribution_weights / total_weight
            attribution_frame = attribution(
                attribution_weights,
                latest.loc[attribution_weights.index],
                model.factor_returns.loc[attribution_month],
                specific,
            )
            attribution_actual = float(
                (
                    attribution_weights
                    * data.monthly_returns.loc[attribution_month].reindex(
                        attribution_weights.index
                    )
                ).sum()
            )
            attribution_diff = float(attribution_frame.sum() - attribution_actual)
            attribution_frame.to_csv(output / "attribution.csv")
            risk_share = risk_contributions(
                attribution_weights,
                latest,
                model.factor_cov,
                model.specific_var,
            )
            risk_share.to_csv(output / "risk_contributions.csv")
    benchmark = data.benchmark_returns.copy()
    if not benchmark.empty:
        benchmark.index = pd.to_datetime(benchmark.index).to_period("M")
        market_series = model.factor_returns["market"]
        common_months = market_series.index.intersection(benchmark.index)
        market_correlation = (
            float(market_series.loc[common_months].corr(benchmark.loc[common_months]))
            if len(common_months) > 2
            else None
        )
    else:
        market_correlation = None
    snapshot_manifest = _snapshot_manifest(clean_dir)
    governance_actions = (
        clean_dir / "governance" / "corporate_actions.parquet"
    )
    summary: dict[str, Any] = {
        "generated_at": pd.Timestamp.now().isoformat(),
        "clean_dir": str(clean_dir),
        "snapshot_id": snapshot_manifest.get("snapshot_id")
        if snapshot_manifest
        else None,
        "snapshot_status": snapshot_manifest.get("status")
        if snapshot_manifest
        else None,
        "data_hash": snapshot_manifest.get("data_hash")
        if snapshot_manifest
        else None,
        "config_hash": snapshot_manifest.get("config_hash")
        if snapshot_manifest
        else None,
        "start": start,
        "end": end,
        "factor_names": model.factor_names,
        "dropped_style_factors": list(model.dropped),
        "market_mode": "cap_weighted",
        "industry_scheme": industry_scheme,
        "factor_cov_shrinkage": covariance_shrinkage,
        "common_residual": common_residual,
        "gap_review": str(gap_review) if gap_review else None,
        "gap_decisions": list(gap_decisions),
        "gap_excluded": gap_excluded,
        "market_factor_correlation": market_correlation,
        "months": int(len(model.factor_returns)),
        "mean_r2": float(model.r2.mean()) if len(model.r2) else None,
        "mean_obs": float(model.n_obs.mean()) if len(model.n_obs) else None,
        "specific_vol_median": float(model.specific_var.median()),
        "validation": validation,
        "attribution": {
            "date": str(attribution_month),
            "total": float(attribution_frame.sum()),
            "actual": attribution_actual,
            "reconciliation": attribution_diff,
            "items": {str(key): float(value) for key, value in attribution_frame.items()},
            "risk_share": {str(key): float(value) for key, value in risk_share.items()},
        },
        "shares_available": data.shares_available,
        "corporate_actions_available": governance_actions.is_file()
        or (PROJECT_ROOT / "data" / "clean" / "corporate_actions.parquet").is_file(),
    }
    monthly = validation.pop("monthly", [])
    if monthly:
        pd.DataFrame(monthly).to_csv(output / "validation_monthly.csv", index=False)
    with _step(logger, "write_summary", "report"):
        (output / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    lines = [
        "# Barra-style 風險模型（reduced）",
        "",
        f"產生時間：{summary['generated_at']}",
        f"資料：`{clean_dir}` · {start}–{end}",
        f"- Snapshot：`{summary['snapshot_id'] or '未指定（live clean dir）'}`"
        f"（status={summary['snapshot_status'] or '—'}）",
        f"- Data hash：`{summary['data_hash'] or '—'}`",
        "",
        "## 模型",
        "",
        f"- 因子：{', '.join(model.factor_names)}",
        f"- 產業分組：{industry_scheme}；factor covariance shrinkage：{covariance_shrinkage:.2f}",
        f"- 市場因子：cap-weighted（與 TAIEX 月報酬相關 {market_correlation:.3f}）"
        if market_correlation is not None
        else "- 市場因子：cap-weighted",
        f"- 被移除的 style：{', '.join(model.dropped) or '無'}",
        f"- 月數：{summary['months']}",
        f"- 平均橫斷面檔數：{summary['mean_obs']:.1f}",
        f"- 平均 R²：{summary['mean_r2']:.3f}",
        f"- specific vol 中位數：{summary['specific_vol_median']:.3f}",
        f"- Size 可用：{data.shares_available}",
        f"- 公司行動表可用：{summary['corporate_actions_available']}",
        "",
        "## 最近月歸因",
        "",
        f"日期：{attribution_month}；總貢獻：{float(attribution_frame.sum()):.6f}；"
        f"實際報酬：{attribution_actual:.6f}；差額：{attribution_diff:.2e}",
        "",
        "| 因子／個股 | 報酬貢獻 | 風險占比 |",
        "|---|---:|---:|",
        *[
            f"| {name} | {value:.6f} | {risk_share.get(name, float('nan')):.3f} |"
            for name, value in attribution_frame.items()
        ],
        "",
        "風險占比可為負（避險效果），合計為 1。",
        "",
        "## 樣本外風險驗證",
        "",
        "| 模型 | bias statistic | 近似 95% 區間 | 月數 |",
        "|---|---:|---|---:|",
    ]
    for key, label in (
        ("factor", "Barra-style（等權，全市場）"),
        ("factor_cap", "Barra-style（市值加權）"),
        ("factor_common", "Barra-style（共同子集）"),
        ("ledoit_wolf", "Ledoit-Wolf（共同子集）"),
        ("historical", "Historical equal-weight（共同子集）"),
    ):
        item = validation.get(key, {})
        lines.append(
            f"| {label} | {item.get('bias', float('nan')):.3f} | "
            f"{item.get('lower', float('nan')):.3f}–{item.get('upper', float('nan')):.3f} | "
            f"{item.get('months', 0)} |"
        )
    random = validation.get("random_portfolios")
    if random:
        lines += [
            "",
            "### 隨機組合壓力檢定",
            "",
            f"- 隨機等權組合數：{random.get('count', 0)}（每月重新抽樣）",
            f"- bias 中位數：{random.get('median', float('nan')):.3f}",
            f"- 10–90 百分位：{random.get('p10', float('nan')):.3f}–{random.get('p90', float('nan')):.3f}",
            f"- 落在等權區間內比例：{random.get('within_interval', float('nan')):.1%}",
        ]
    if validation.get("periods"):
        lines += ["", "### 分期 bias（僅供警示）", "", "| 期間 | bias | 區間 | 月數 |", "|---|---:|---|---:|"]
        for period, item in validation["periods"].items():
            lines.append(
                f"| {period} | {item.get('bias', float('nan')):.3f} | "
                f"{item.get('lower', float('nan')):.3f}–{item.get('upper', float('nan')):.3f} | "
                f"{item.get('months', 0)} |"
            )
    lines += [
        "",
        "## 限制",
        "",
        "- 這是 reduced model，不是 Barra 官方模型。",
        "- 曝露已落後一期，避免同月 look-ahead；因子報酬以月底曝露解釋次月報酬。",
        "- 若 `shares_available=False`，Size 被移除；不能稱為完整 Barra-style。",
        "- 公司行動已套用到 pilot 與 306 檔快取；2,218 檔候選仍需逐檔確認。",
        "- 177 筆 open/data-error flags 預設排除；若含真實極端行情，會低估尾端風險（bias 可能偏小）。",
        "- Size 保留；無 Size 對照只作診斷，不因 bias 數字取捨。",
        "- 2025–2026 為最終 holdout，已實體隔離；本報告只使用 2024-12-31 以前。",
        "- 驗證區間依月數變動；24 個月檢定力弱。",
        "- 隨機組合的 bias 分布是描述性壓力檢定，不是獨立統計檢定。",
    ]
    with _step(logger, "write_report", "report"):
        (output / "risk_report.md").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Reduced Barra-style 風險模型")
    parser.add_argument("--clean-dir", default=None)
    parser.add_argument("--snapshot", default=None, help="clean_full snapshot id")
    parser.add_argument("--start", default=None)
    parser.add_argument("--end", default=None)
    parser.add_argument("--output", default="reports/risk_v1")
    parser.add_argument("--industry-scheme", choices=["g7", "g12"], default=None)
    parser.add_argument("--cov-shrinkage", type=float, default=None)
    parser.add_argument("--factor-halflife", type=float, default=None)
    parser.add_argument("--common-residual", action="store_true")
    parser.add_argument("--gap-review", default=None, help="gap review decisions CSV")
    parser.add_argument("--no-size", action="store_true", help="不使用 shares/Size（診斷）")
    args = parser.parse_args()
    cfg = load_config()
    start = args.start or str(cfg.get("risk.start", "2013-01-01"))
    end = args.end or str(cfg.get("risk.end", "2024-12-31"))
    clean_dir = _snapshot_dir(args.snapshot) if args.snapshot else _clean_dir(args.clean_dir)
    with run_log(
        "risk",
        trigger="schedule",
        metadata={
            "clean_dir": str(clean_dir),
            "snapshot": args.snapshot,
            "start": start,
            "end": end,
        },
    ) as logger:
        summary = run(
            clean_dir,
            start=start,
            end=end,
            output=PROJECT_ROOT / args.output,
            min_obs=int(cfg.get("risk.min_obs", 30)),
            halflife=args.factor_halflife
            if args.factor_halflife is not None
            else float(cfg.get("risk.factor_halflife_months", 12)),
            min_train=int(cfg.get("risk.validation_min_train_months", 36)),
            industry_scheme=args.industry_scheme
            or str(cfg.get("risk.industry_scheme", "g7")),
            covariance_shrinkage=args.cov_shrinkage
            if args.cov_shrinkage is not None
            else float(cfg.get("risk.factor_cov_shrinkage", 0.0)),
            common_residual=args.common_residual,
            gap_review=(
                PROJECT_ROOT / args.gap_review
                if args.gap_review
                else PROJECT_ROOT / str(cfg.get("risk.gap_review", ""))
                if cfg.get("risk.gap_review")
                else None
            ),
            gap_decisions=tuple(
                cfg.get(
                    "risk.gap_decisions", ["open", "exclude_data_error"]
                )
            ),
            use_shares=not args.no_size,
            logger=logger,
        )
        logger.finish(
            counts={
                "months": summary["months"],
                "mean_obs": summary["mean_obs"],
                "factor_bias": summary["validation"]["factor"].get("bias"),
            },
            artifacts=[
                str(PROJECT_ROOT / args.output / "summary.json"),
                str(PROJECT_ROOT / args.output / "risk_report.md"),
            ],
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
