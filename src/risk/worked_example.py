"""產生風險模型的「實際代入」示例，供模型頁逐矩陣說明。

這個模組只讀取已凍結 snapshot 與風險報告設定，重跑一次因子模型，
把最新月的 X、F、D、w 與逐步矩陣運算寫成 JSON；不修改 summary 或任何
研究結果。輸出檔預設放在報告旁，命名為 `worked_example.json`。

使用方式：

    uv run python -m src.risk.worked_example \
        --report reports/risk_v1_snapshot_306_complete/summary.json

限制：
- 示例組合採等權，與 walk-forward 的主要檢定一致；換 w 不會改變 X、F、D。
- 只使用報告設定的研究期間；2025–2026 holdout 不會被讀取。
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT
from src.risk.data import apply_gap_mask, load_risk_data
from src.risk.exposures import compute_exposures
from src.risk.model import fit_factor_model, ledoit_wolf_cov

_SCHEMA_VERSION = 1
_PREVIEW_ROWS = 8


def _json_number(value: Any, digits: int = 8) -> float | None:
    """把 numpy／pandas 數值轉成可序列化的 float；非有限值回 None。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


def _names(clean_dir: Path) -> dict[str, str]:
    path = clean_dir / "security_master.parquet"
    if not path.is_file():
        return {}
    frame = pd.read_parquet(path)
    if not {"stock_id", "name"} <= set(frame.columns):
        return {}
    return {str(row.stock_id): str(row.name) for row in frame.itertuples(index=False)}


def _industry_map(data: Any) -> dict[str, str]:
    series = getattr(data, "industry", None)
    if series is None:
        return {}
    return {str(key): str(value) for key, value in series.items()}


def _weight_rows(
    weights: pd.Series,
    names: dict[str, str],
    industry: dict[str, str],
    *,
    limit: int = 10,
    alternative: pd.Series | None = None,
) -> dict[str, Any]:
    ordered = weights.sort_values(ascending=False)
    rows = [
        {
            "stock_id": str(stock),
            "name": names.get(str(stock), str(stock)),
            "industry": industry.get(str(stock), "—"),
            "weight": _json_number(value),
            "alt_weight": _json_number(alternative.get(stock)) if alternative is not None else None,
        }
        for stock, value in ordered.head(limit).items()
    ]
    rest = ordered.iloc[limit:]
    rest_alt = alternative.reindex(rest.index).sum() if alternative is not None else None
    return {
        "count": int(len(ordered)),
        "sum": _json_number(ordered.sum()),
        "alt_sum": _json_number(alternative.reindex(ordered.index).sum())
        if alternative is not None
        else None,
        "top": rows,
        "others": {
            "count": int(len(rest)),
            "weight": _json_number(rest.sum()) if len(rest) else 0.0,
            "alt_weight": _json_number(rest_alt) if rest_alt is not None else None,
        },
    }


def _factor_example(
    *,
    model_id: str,
    title: str,
    data: Any,
    exposures: pd.DataFrame,
    model: Any,
    names: dict[str, str],
    industry: dict[str, str],
) -> dict[str, Any]:
    """Barra-style：wᵀ X F Xᵀ w + wᵀ D w 的實際代入。"""
    month = model.factor_returns.index[-1]
    exposure_month = month - 1
    latest = exposures.loc[exposures["date"] == exposure_month].set_index("stock_id")
    returns = data.monthly_returns.loc[month]
    stocks = returns.dropna().index.intersection(latest.index)
    if len(stocks) == 0:
        raise ValueError(f"{month} 沒有可用的股票")
    weights = pd.Series(1.0 / len(stocks), index=stocks)
    specific = model.specific_returns.loc[month].dropna()
    common = weights.index.intersection(specific.index)
    weights = weights.reindex(common).dropna()
    weights = weights / weights.sum()
    cap_weights = None
    if exposure_month in data.market_cap.index:
        cap = data.market_cap.loc[exposure_month].reindex(weights.index).clip(lower=0).fillna(0.0)
        if cap.sum() > 0:
            cap_weights = cap / cap.sum()

    factors = [str(name) for name in model.factor_cov.index]
    matrix = latest.loc[weights.index, factors].fillna(0.0)
    covariance = model.factor_cov.loc[factors, factors]
    specific_var = model.specific_var.reindex(weights.index)
    specific_var = specific_var.fillna(float(model.specific_var.median()))

    w = weights.to_numpy(dtype=float)
    x = matrix.to_numpy(dtype=float)
    f = covariance.to_numpy(dtype=float)
    d = specific_var.to_numpy(dtype=float)

    exposure_vector = x.T @ w
    cov_exposure = f @ exposure_vector
    factor_variance = float(exposure_vector @ cov_exposure)
    specific_contribution = (w**2) * d
    specific_variance = float(specific_contribution.sum())
    # 用原式 wᵀXFXᵀw 再算一次，確認矩陣方向沒有接錯。
    direct_factor = float(w @ x @ f @ x.T @ w)
    if abs(direct_factor - factor_variance) > 1e-10:
        raise ValueError(
            f"矩陣運算不一致：step={factor_variance:.12f} direct={direct_factor:.12f}"
        )
    total_variance = max(factor_variance + specific_variance, 0.0)
    total_vol = math.sqrt(total_variance)
    factor_contributions = exposure_vector * cov_exposure

    contribution_rows = [
        {
            "stock_id": str(stock),
            "name": names.get(str(stock), str(stock)),
            "industry": industry.get(str(stock), "—"),
            "weight": _json_number(weights.loc[stock]),
            "specific_variance": _json_number(specific_var.loc[stock]),
            "contribution": _json_number(value),
            "share": _json_number(value / specific_variance) if specific_variance > 0 else None,
        }
        for stock, value in sorted(
            zip(weights.index, specific_contribution, strict=False),
            key=lambda item: item[1],
            reverse=True,
        )
    ]

    exposure_rows = [
        {
            "stock_id": str(stock),
            "name": names.get(str(stock), str(stock)),
            "industry": industry.get(str(stock), "—"),
            "weight": _json_number(weights.loc[stock]),
            "values": [_json_number(value, 6) for value in matrix.loc[stock].to_numpy()],
        }
        for stock in weights.index
    ]

    factor_rows = [
        {
            "factor": factor,
            "portfolio_exposure": _json_number(exposure_vector[index]),
            "cov_times_exposure": _json_number(cov_exposure[index]),
            "contribution": _json_number(factor_contributions[index]),
            "share": _json_number(factor_contributions[index] / factor_variance)
            if factor_variance > 0
            else None,
        }
        for index, factor in enumerate(factors)
    ]

    return {
        "model_id": model_id,
        "title": title,
        "kind": "factor",
        "as_of": str(month),
        "exposure_as_of": str(exposure_month),
        "n_stocks": int(len(weights)),
        "n_factors": int(len(factors)),
        "factor_names": factors,
        "weights": _weight_rows(weights, names, industry, alternative=cap_weights),
        "exposure_rows": exposure_rows,
        "exposure_preview_rows": _PREVIEW_ROWS,
        "factor_cov": {
            "factor_names": factors,
            "values": [
                [_json_number(value) for value in covariance.loc[factor].to_numpy()]
                for factor in factors
            ],
        },
        "specific": {
            "top": contribution_rows[:10],
            "others": {
                "count": max(0, len(contribution_rows) - 10),
                "contribution": _json_number(
                    sum(row["contribution"] or 0.0 for row in contribution_rows[10:])
                ),
            },
            "median": _json_number(model.specific_var.median()),
            "sum": _json_number(specific_variance),
        },
        "steps": {
            "exposure_vector": [
                {"factor": factor, "value": _json_number(exposure_vector[index])}
                for index, factor in enumerate(factors)
            ],
            "cov_times_exposure": [
                {"factor": factor, "value": _json_number(cov_exposure[index])}
                for index, factor in enumerate(factors)
            ],
            "factor_rows": factor_rows,
            "factor_variance": _json_number(factor_variance),
            "specific_variance": _json_number(specific_variance),
            "total_variance": _json_number(total_variance),
            "total_vol_monthly": _json_number(total_vol),
            "total_vol_annual": _json_number(total_vol * math.sqrt(12.0)),
            "factor_share": _json_number(factor_variance / total_variance)
            if total_variance > 0
            else None,
            "specific_share": _json_number(specific_variance / total_variance)
            if total_variance > 0
            else None,
        },
        "lineage": [
            {
                "step": "月報酬與市值",
                "detail": f"{month} 月報酬；{exposure_month} 月底曝露；{len(weights)} 檔進入示例。",
            },
            {
                "step": "X（N×K）",
                "detail": "beta／momentum／resid_vol／liquidity／value／size 為橫斷面 z-score；產業為 0/1 虛擬變數。",
            },
            {
                "step": "F（K×K）",
                "detail": (
                    f"{len(model.factor_returns)} 個月因子報酬的 EWMA covariance"
                    "（half-life 12 個月）＋半正定修正。"
                ),
            },
            {
                "step": "D（N×N）",
                "detail": "迴歸殘差平方的 EWMA；缺值以中位數補；只有對角線進入 wᵀDw。",
            },
            {
                "step": "w（N×1）",
                "detail": "示例採等權 1/N；換成市值權重或主動權重時，X、F、D 不變。",
            },
        ],
    }


def _common_subset(data: Any) -> tuple[pd.DataFrame, pd.Series]:
    """取最後一個月往前 60 個月都完整的股票；與 walk-forward 的共同子集一致。"""
    trailing = data.monthly_returns.tail(60)
    common = trailing.dropna(axis=1, how="any").columns
    if len(common) == 0:
        raise ValueError("沒有 60 個月完整的股票")
    weights = pd.Series(1.0 / len(common), index=common)
    return trailing.loc[:, common], weights


def _ledoit_wolf_example(
    *,
    model_id: str,
    title: str,
    data: Any,
    names: dict[str, str],
    industry: dict[str, str],
) -> dict[str, Any]:
    """Σ_LW = (1−δ)S + δ μ I 的實際代入。"""
    trailing, weights = _common_subset(data)
    sample = trailing.cov()
    lw = ledoit_wolf_cov(trailing)
    n = len(weights)
    values = weights.to_numpy(dtype=float)
    sample_variance = float(values @ sample.to_numpy(dtype=float) @ values)
    lw_variance = float(values @ lw.to_numpy(dtype=float) @ values)
    from sklearn.covariance import LedoitWolf

    delta = float(LedoitWolf().fit(trailing.to_numpy(dtype=float)).shrinkage_)
    mu = float(np.trace(sample.to_numpy(dtype=float)) / n)
    preview = list(weights.index[:_PREVIEW_ROWS])
    return {
        "model_id": model_id,
        "title": title,
        "kind": "ledoit_wolf",
        "as_of": str(trailing.index[-1]),
        "window_months": int(len(trailing)),
        "n_stocks": int(n),
        "shrinkage": _json_number(delta),
        "mu": _json_number(mu),
        "weights": _weight_rows(weights, names, industry),
        "preview_stocks": [
            {
                "stock_id": str(stock),
                "name": names.get(str(stock), str(stock)),
                "industry": industry.get(str(stock), "—"),
            }
            for stock in preview
        ],
        "sample_cov": {
            "stock_ids": [str(stock) for stock in preview],
            "values": [
                [_json_number(sample.loc[row, column]) for column in preview]
                for row in preview
            ],
        },
        "lw_cov": {
            "stock_ids": [str(stock) for stock in preview],
            "values": [
                [_json_number(lw.loc[row, column]) for column in preview]
                for row in preview
            ],
        },
        "steps": {
            "sample_variance": _json_number(sample_variance),
            "lw_variance": _json_number(lw_variance),
            "vol_monthly": _json_number(math.sqrt(max(lw_variance, 0.0))),
            "vol_annual": _json_number(math.sqrt(max(lw_variance, 0.0)) * math.sqrt(12.0)),
            "one_minus_delta": _json_number(1.0 - delta),
            "delta_mu": _json_number(delta * mu),
        },
        "lineage": [
            {
                "step": "報酬矩陣",
                "detail": f"{len(trailing)} 個月 × {n} 檔完整月報酬；最後一個月 {trailing.index[-1]}。",
            },
            {
                "step": "S（N×N）",
                "detail": "樣本 covariance；對角線是個股變異數，非對角線是共變異數。",
            },
            {
                "step": "δ 與 μ",
                "detail": f"δ = {delta:.4f}；μ = trace(S)/N = {mu:.6f}。",
            },
            {
                "step": "Σ_LW（N×N）",
                "detail": "Σ_LW = (1−δ)S + δ μ I；I 是 N×N 單位矩陣，只有對角線為 1。",
            },
        ],
    }


def _historical_example(
    *,
    model_id: str,
    title: str,
    data: Any,
    names: dict[str, str],
    industry: dict[str, str],
) -> dict[str, Any]:
    """σ = std(wᵀr_t) 的實際代入。"""
    trailing, weights = _common_subset(data)
    portfolio = (trailing * weights.reindex(trailing.columns).fillna(0.0)).sum(axis=1)
    std = float(portfolio.std(ddof=1))
    rows = [
        {"month": str(month), "return": _json_number(value)}
        for month, value in portfolio.items()
    ]
    last_month = trailing.index[-1]
    last_returns = data.monthly_returns.loc[last_month].reindex(weights.index)
    vector = [
        {
            "stock_id": str(stock),
            "name": names.get(str(stock), str(stock)),
            "weight": _json_number(weights.loc[stock]),
            "return": _json_number(last_returns.get(stock)),
        }
        for stock in weights.index[:4]
    ]
    return {
        "model_id": model_id,
        "title": title,
        "kind": "historical",
        "as_of": str(trailing.index[-1]),
        "window_months": int(len(portfolio)),
        "n_stocks": int(len(weights)),
        "weights": _weight_rows(weights, names, industry),
        "monthly_returns": rows,
        "vector": vector,
        "steps": {
            "mean": _json_number(portfolio.mean()),
            "std": _json_number(std),
            "vol_monthly": _json_number(std),
            "vol_annual": _json_number(std * math.sqrt(12.0)),
            "min": _json_number(portfolio.min()),
            "max": _json_number(portfolio.max()),
        },
        "lineage": [
            {
                "step": "月報酬",
                "detail": f"{len(portfolio)} 個月 × {len(weights)} 檔完整月報酬。",
            },
            {
                "step": "wᵀr_t",
                "detail": "每月把 N 檔報酬依權重加總成一個投資組合報酬純量。",
            },
            {
                "step": "std",
                "detail": "對這 60 個純量取樣本標準差（ddof=1），不估計因子結構。",
            },
        ],
    }


def build(report_path: Path) -> dict[str, Any]:
    """讀取風險報告設定，重跑模型並回傳示例 JSON。"""
    summary = json.loads(report_path.read_text(encoding="utf-8"))
    clean_dir = Path(summary["clean_dir"])
    if not clean_dir.is_absolute():
        clean_dir = PROJECT_ROOT / clean_dir
    start = str(summary["start"])
    end = str(summary["end"])
    scheme = str(summary.get("industry_scheme") or "g7")
    gap_review = summary.get("gap_review")
    gap_path = Path(gap_review) if gap_review else None
    if gap_path is not None and not gap_path.is_absolute():
        gap_path = PROJECT_ROOT / gap_path
    decisions = tuple(summary.get("gap_decisions") or ("open", "exclude_data_error"))

    data = load_risk_data(clean_dir, start=start, end=end)
    if gap_path is not None:
        apply_gap_mask(data.monthly_returns, gap_path, decisions=decisions)
    exposures = compute_exposures(data, industry_scheme=scheme)
    model = fit_factor_model(
        exposures,
        data.monthly_returns,
        data.market_cap,
        min_obs=30,
        halflife=12.0,
        lag_exposures=True,
        covariance_shrinkage=float(summary.get("factor_cov_shrinkage") or 0.0),
        common_residual=bool(summary.get("common_residual")),
    )
    names = _names(clean_dir)
    industry = _industry_map(data)
    model_id = "reduced_barra_g12" if scheme == "g12" else "reduced_barra_v1"
    title = "Reduced Barra-style g12" if scheme == "g12" else "Reduced Barra-style v1"
    models = {
        model_id: _factor_example(
            model_id=model_id,
            title=title,
            data=data,
            exposures=exposures,
            model=model,
            names=names,
            industry=industry,
        )
    }
    if model_id == "reduced_barra_v1":
        models["ledoit_wolf"] = _ledoit_wolf_example(
            model_id="ledoit_wolf",
            title="Ledoit-Wolf",
            data=data,
            names=names,
            industry=industry,
        )
        models["historical_equal_weight"] = _historical_example(
            model_id="historical_equal_weight",
            title="Historical equal-weight",
            data=data,
            names=names,
            industry=industry,
        )
    _write_exposure_csv(models[model_id], report_path.parent, scheme)
    return {
        "schema_version": _SCHEMA_VERSION,
        "generated_at": pd.Timestamp.now().isoformat(),
        "report": str(report_path.relative_to(PROJECT_ROOT))
        if report_path.is_relative_to(PROJECT_ROOT)
        else str(report_path),
        "snapshot_id": summary.get("snapshot_id"),
        "industry_scheme": scheme,
        "models": models,
    }


def _write_exposure_csv(example: dict[str, Any], directory: Path, scheme: str) -> None:
    """把示例實際使用的 X、w、D 寫成 CSV，讓使用者可自行驗算。"""
    factor_names = list(example.get("factor_names") or [])
    rows = example.get("exposure_rows") or []
    if not rows or not factor_names:
        return
    frame = pd.DataFrame(
        [
            {
                "stock_id": row["stock_id"],
                "name": row["name"],
                "industry": row["industry"],
                "weight": row["weight"],
                **{
                    factor: value
                    for factor, value in zip(factor_names, row.get("values") or [], strict=False)
                },
            }
            for row in rows
        ]
    )
    path = directory / f"worked_example_exposures_{scheme}.csv"
    frame.to_csv(path, index=False, encoding="utf-8-sig")
    example["exposure_csv"] = (
        str(path.relative_to(PROJECT_ROOT))
        if path.is_relative_to(PROJECT_ROOT)
        else str(path)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="產生風險模型實際代入示例")
    parser.add_argument("--report", required=True, help="風險報告 summary.json")
    parser.add_argument("--output", help="輸出 JSON；預設為 summary.json 同目錄的 worked_example.json")
    args = parser.parse_args()
    report_path = Path(args.report)
    if not report_path.is_absolute():
        report_path = PROJECT_ROOT / report_path
    output = Path(args.output) if args.output else report_path.parent / "worked_example.json"
    if not output.is_absolute():
        output = PROJECT_ROOT / output
    payload = build(report_path)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {output} ({output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
