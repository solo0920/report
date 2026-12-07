"""IC、Rank IC 與 ICIR。"""

from __future__ import annotations

import numpy as np
import pandas as pd


def cross_sectional_ic(
    df: pd.DataFrame,
    factor: str,
    forward_return: str,
    period: str,
    method: str = "pearson",
    min_names: int = 20,
) -> pd.Series:
    """計算每期橫斷面 IC。

    輸入：`df` 含 factor、forward_return 與 period（例如 revenue_month）。
    輸出：以 period 為 index 的相關係數；有效檔數不足 `min_names` 的期間為 NaN。
    `method="spearman"` 即 Rank IC。
    """
    if method not in {"pearson", "spearman"}:
        raise ValueError("method 必須是 'pearson' 或 'spearman'")
    missing = [
        column
        for column in (factor, forward_return, period, "stock_id")
        if column not in df.columns
    ]
    if missing:
        raise ValueError(f"缺少欄位：{missing}")

    results: dict[object, float] = {}
    for key, group in df.groupby(period, sort=True, observed=True):
        sample = group[[factor, forward_return]].dropna()
        if len(sample) < max(min_names, 2):
            results[key] = np.nan
            continue
        results[key] = float(sample[factor].corr(sample[forward_return], method=method))

    return pd.Series(results, name=f"ic_{method}").sort_index()


def ic_summary(ic: pd.Series) -> dict[str, float]:
    """彙總 IC 數列：期數、均值、標準差、ICIR、正比率。"""
    valid = pd.Series(ic).dropna().astype(float)
    count = len(valid)
    if count == 0:
        return {
            "n_periods": 0.0,
            "ic_mean": np.nan,
            "ic_std": np.nan,
            "icir": np.nan,
            "positive_rate": np.nan,
        }

    mean = float(valid.mean())
    std = float(valid.std(ddof=1)) if count > 1 else np.nan
    icir = mean / std if std and np.isfinite(std) else np.nan
    return {
        "n_periods": float(count),
        "ic_mean": mean,
        "ic_std": std,
        "icir": float(icir),
        "positive_rate": float((valid > 0).mean()),
    }
