"""執行 reduced Barra-style 風險模型與 Ledoit-Wolf 基準。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT, load_config
from src.risk.data import RiskData, load_risk_data
from src.risk.exposures import compute_exposures
from src.risk.model import (
    attribution,
    bias_statistic,
    fit_factor_model,
    ledoit_wolf_cov,
    portfolio_risk,
)


def _clean_dir(value: str | None) -> Path:
    if value:
        return Path(value)
    full = PROJECT_ROOT / "data" / "clean_full"
    return full if (full / "daily_prices.parquet").is_file() else PROJECT_ROOT / "data" / "clean"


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
) -> dict[str, Any]:
    """擴展窗滾動驗證；每月只用前一個月以前的資料估計。"""
    months = sorted(data.monthly_returns.index)
    factor_rows: list[dict[str, Any]] = []
    lw_rows: list[dict[str, Any]] = []
    historical_rows: list[dict[str, Any]] = []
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
            )
        except ValueError:
            continue
        prev_month = max(train_exposures["date"])
        latest = train_exposures.loc[train_exposures["date"] == prev_month].set_index("stock_id")
        test_returns = data.monthly_returns.loc[test_month]
        weights = _equal_weights(test_returns, latest.reset_index())
        if weights.empty:
            continue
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
        exposure_frame = latest.loc[common]
        risk = portfolio_risk(common_weights, exposure_frame, model.factor_cov, model.specific_var)
        realized = float((common_weights * test_returns.reindex(common)).sum())
        factor_rows.append(
            {
                "date": str(test_month),
                "realized": realized,
                "predicted_vol": risk["total_vol"],
                "factor_vol": risk["factor_vol"],
                "specific_vol": risk["specific_vol"],
            }
        )
        cov = ledoit_wolf_cov(trailing.loc[:, common])
        values = common_weights.to_numpy(dtype=float)
        lw_vol = float(np.sqrt(values @ cov.to_numpy(dtype=float) @ values))
        if np.isfinite(lw_vol) and lw_vol > 0:
            lw_rows.append(
                {
                    "date": str(test_month),
                    "realized": realized,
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
                    "realized": realized,
                    "predicted_vol": historical_vol,
                }
            )
    factor_frame = pd.DataFrame(factor_rows)
    lw_frame = pd.DataFrame(lw_rows)
    historical_frame = pd.DataFrame(historical_rows)
    result: dict[str, Any] = {
        "months": len(factor_frame),
        "factor": {},
        "ledoit_wolf": {},
    }
    if not factor_frame.empty:
        result["factor"] = bias_statistic(
            factor_frame["realized"], factor_frame["predicted_vol"]
        )
    if not lw_frame.empty:
        result["ledoit_wolf"] = bias_statistic(
            lw_frame["realized"], lw_frame["predicted_vol"]
        )
    if not historical_frame.empty:
        result["historical"] = bias_statistic(
            historical_frame["realized"], historical_frame["predicted_vol"]
        )
    result["periods"] = {}
    for label, start, end in (
        ("2019–2022", "2019-01", "2022-12"),
        ("2023–2024", "2023-01", "2024-12"),
    ):
        subset = factor_frame.loc[
            (factor_frame["date"] >= start) & (factor_frame["date"] <= end)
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
) -> dict[str, Any]:
    data = load_risk_data(clean_dir, start=start, end=end)
    exposures = compute_exposures(data)
    model = fit_factor_model(
        exposures,
        data.monthly_returns,
        data.market_cap,
        min_obs=min_obs,
        halflife=halflife,
    )
    validation = walk_forward(
        data,
        exposures,
        min_train=min_train,
        min_obs=min_obs,
        halflife=halflife,
    )
    output.mkdir(parents=True, exist_ok=True)
    model.factor_returns.to_csv(output / "factor_returns.csv")
    model.factor_cov.to_csv(output / "factor_cov.csv")
    latest_exposures = exposures.loc[exposures["date"] == exposures["date"].max()].set_index("stock_id")
    latest_exposures.to_csv(output / "latest_exposures.csv")
    attribution_frame = pd.Series(dtype=float)
    attribution_month = model.factor_returns.index[-1]
    latest = exposures.loc[exposures["date"] == attribution_month].set_index("stock_id")
    weights = _equal_weights(data.monthly_returns.loc[attribution_month], latest.reset_index())
    if not weights.empty:
        attribution_frame = attribution(
            weights,
            latest.loc[weights.index],
            model.factor_returns.loc[attribution_month],
            model.specific_returns.loc[attribution_month],
        )
        attribution_frame.to_csv(output / "attribution.csv")
    summary: dict[str, Any] = {
        "generated_at": pd.Timestamp.now().isoformat(),
        "clean_dir": str(clean_dir),
        "start": start,
        "end": end,
        "factor_names": model.factor_names,
        "dropped_style_factors": list(model.dropped),
        "months": int(len(model.factor_returns)),
        "mean_r2": float(model.r2.mean()) if len(model.r2) else None,
        "mean_obs": float(model.n_obs.mean()) if len(model.n_obs) else None,
        "specific_vol_median": float(model.specific_var.median()),
        "validation": validation,
        "attribution": {
            "date": str(attribution_month),
            "total": float(attribution_frame.sum()),
            "items": {str(key): float(value) for key, value in attribution_frame.items()},
        },
        "shares_available": data.shares_available,
        "corporate_actions_available": (
            PROJECT_ROOT / "data" / "clean" / "corporate_actions.parquet"
        ).is_file(),
    }
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# Barra-style 風險模型（reduced）",
        "",
        f"產生時間：{summary['generated_at']}",
        f"資料：`{clean_dir}` · {start}–{end}",
        "",
        "## 模型",
        "",
        f"- 因子：{', '.join(model.factor_names)}",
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
        f"日期：{attribution_month}；總貢獻：{float(attribution_frame.sum()):.6f}",
        "",
        "| 因子／個股 | 貢獻 |",
        "|---|---:|",
        *[f"| {name} | {value:.6f} |" for name, value in attribution_frame.items()],
        "",
        "## 樣本外風險驗證",
        "",
        "| 模型 | bias statistic | 近似 95% 區間 | 月數 |",
        "|---|---:|---|---:|",
    ]
    for key, label in (
        ("factor", "Barra-style"),
        ("ledoit_wolf", "Ledoit-Wolf"),
        ("historical", "Historical equal-weight"),
    ):
        item = validation.get(key, {})
        lines.append(
            f"| {label} | {item.get('bias', float('nan')):.3f} | "
            f"{item.get('lower', float('nan')):.3f}–{item.get('upper', float('nan')):.3f} | "
            f"{item.get('months', 0)} |"
        )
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
        "- 若 `shares_available=False`，Size 被移除；不能稱為完整 Barra-style。",
        "- `close_adj` 的公司行動修正完成前，報酬與風險數字僅供原型參考。",
        "- 驗證區間依月數變動；24 個月檢定力弱。",
    ]
    (output / "risk_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Reduced Barra-style 風險模型")
    parser.add_argument("--clean-dir", default=None)
    parser.add_argument("--start", default=None)
    parser.add_argument("--end", default=None)
    parser.add_argument("--output", default="reports/risk_v1")
    args = parser.parse_args()
    cfg = load_config()
    start = args.start or str(cfg.get("risk.start", "2013-01-01"))
    end = args.end or str(cfg.get("risk.end", "2024-12-31"))
    summary = run(
        _clean_dir(args.clean_dir),
        start=start,
        end=end,
        output=PROJECT_ROOT / args.output,
        min_obs=int(cfg.get("risk.min_obs", 30)),
        halflife=float(cfg.get("risk.factor_halflife_months", 12)),
        min_train=int(cfg.get("risk.validation_min_train_months", 36)),
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
