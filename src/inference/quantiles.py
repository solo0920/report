"""因子分組排序。"""

from __future__ import annotations

import numpy as np
import pandas as pd


def assign_quantile_groups(
    df: pd.DataFrame,
    factor: str,
    period: str,
    n_groups: int,
    min_names: int = 20,
) -> pd.DataFrame:
    """每期依因子由小到大分組（1 = 最低、n_groups = 最高）。

    輸入：`df` 含 stock_id、factor、period。
    輸出：原表加上 `group` 欄（NaN 表示該期檔數不足或因子缺值）。
    同值以 stock_id 排序做決定性 tie-break，確保重現性。
    """
    if n_groups < 2:
        raise ValueError("n_groups 必須 >= 2")
    missing = [column for column in (factor, period, "stock_id") if column not in df.columns]
    if missing:
        raise ValueError(f"缺少欄位：{missing}")

    result = df.copy()
    result["group"] = np.nan

    for _, group in df.groupby(period, sort=True, observed=True):
        valid = group[factor].notna()
        if int(valid.sum()) < max(min_names, n_groups):
            continue
        sample = group.loc[valid].sort_values(["stock_id", factor])
        ranks = sample[factor].rank(method="first")
        labels = pd.qcut(ranks, n_groups, labels=False) + 1
        result.loc[sample.index, "group"] = labels.to_numpy(dtype=float)

    return result
