"""投資組合建構：等權重與流動性部位上限。"""

from __future__ import annotations

import pandas as pd

_TOLERANCE = 1e-12


def cap_position_weights(
    weights: pd.Series,
    adv_twd: pd.Series,
    portfolio_value_twd: float,
    cap_pct_of_adv: float,
    max_iterations: int = 100,
) -> pd.Series:
    """套用「單檔部位 ≤ 60 日均成交金額 × cap%」的上限。

    輸入：
      - `weights`：原始目標權重（市值佔投資組合比例），index 為股票代號。
      - `adv_twd`：各股票 60 日均成交金額。
      - `portfolio_value_twd`：投資組合規模（決定 ADV 上限換算成權重的比例）。
      - `cap_pct_of_adv`：部位上限佔 ADV 比例（SPEC 主版本 5%）。
    輸出：調整後權重；若所有股票都觸及上限，總權重可能小於原本目標（其餘為現金）。

    作法：等權重先建倉，超過上限者截斷，再依「剩餘空間」比例分配給未達上限者，
    反覆直到沒有違規或所有股票都已達上限。
    """
    if portfolio_value_twd <= 0:
        raise ValueError("portfolio_value_twd 必須為正數")
    if not 0 < cap_pct_of_adv <= 1:
        raise ValueError("cap_pct_of_adv 必須介於 (0, 1]")
    if weights.isna().any() or (weights < 0).any():
        raise ValueError("weights 不可有缺失或負值")
    if weights.index.has_duplicates:
        raise ValueError("weights index 不可重複")

    capped = weights.astype(float).copy()
    caps = (adv_twd.reindex(capped.index).astype(float) * cap_pct_of_adv / portfolio_value_twd)
    if caps.isna().any():
        raise ValueError("adv_twd 缺少部分股票資料")

    for _ in range(max_iterations):
        over = capped > caps + _TOLERANCE
        if not over.any():
            break
        excess = float((capped[over] - caps[over]).sum())
        capped[over] = caps[over]

        room = (caps - capped).clip(lower=0.0)
        room[over] = 0.0
        total_room = float(room.sum())
        if total_room <= _TOLERANCE:
            break
        capped += excess * room / total_room
    else:  # pragma: no cover - 正常情況會收斂
        raise RuntimeError("cap_position_weights 未收斂")

    return capped.clip(upper=caps)
