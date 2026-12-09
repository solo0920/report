"""Barra-style 因子曝露：Beta、動能、殘差波動、流動性、Value、Size 與產業。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.risk.data import RiskData

STYLE_FACTORS = ("beta", "momentum", "resid_vol", "liquidity", "value", "size")


def industry_group_7(value: object) -> str:
    if value is None or pd.isna(value):
        return "其他"
    text = str(value)
    if any(key in text for key in ("半導體", "電子", "光電", "通信", "電腦")):
        return "電子"
    if any(key in text for key in ("金融", "保險", "證券")):
        return "金融"
    if any(key in text for key in ("生技", "醫療")):
        return "生技"
    if any(key in text for key in ("航運", "觀光", "貿易", "百貨")):
        return "消費運輸"
    if any(key in text for key in ("建材", "營造", "不動產")):
        return "營建"
    if any(key in text for key in ("油電", "燃氣", "能源")):
        return "能源"
    if any(
        key in text
        for key in (
            "食品",
            "紡織",
            "塑膠",
            "化學",
            "橡膠",
            "水泥",
            "鋼鐵",
            "電機",
            "汽車",
            "機械",
        )
    ):
        return "傳產"
    return "其他"


def industry_group_12(value: object) -> str:
    """12 組：把電子與傳產拆成較細的次產業。"""
    if value is None or pd.isna(value):
        return "其他"
    text = str(value)
    if "半導體" in text:
        return "半導體"
    if any(
        key in text
        for key in ("電子零組件", "電腦", "其他電子", "電子通路", "資訊服務", "數位雲端")
    ):
        return "電子週邊"
    if any(key in text for key in ("光電", "通信", "電子工業")):
        return "光電通信"
    if any(key in text for key in ("金融", "保險", "證券")):
        return "金融"
    if any(key in text for key in ("生技", "醫療")):
        return "生技"
    if any(
        key in text
        for key in ("食品", "紡織", "塑膠", "化學", "橡膠", "造紙", "水泥", "鋼鐵", "玻璃")
    ):
        return "傳產材料"
    if any(key in text for key in ("電機", "汽車", "機械")):
        return "電機汽車"
    if any(key in text for key in ("建材", "營造", "不動產")):
        return "營建"
    if any(
        key in text
        for key in ("航運", "觀光", "貿易", "百貨", "運動休閒", "居家")
    ):
        return "消費運輸"
    if any(key in text for key in ("油電", "燃氣", "綠能", "能源")):
        return "能源"
    return "其他"


INDUSTRY_MAPPERS = {
    "g7": industry_group_7,
    "g12": industry_group_12,
}


def industry_group(value: object) -> str:
    """向後相容：預設 7 組。"""
    return industry_group_7(value)


def _cs_z(frame: pd.DataFrame) -> pd.DataFrame:
    """橫斷面 winsorize（3 MAD）後 z-score。"""
    if frame.empty:
        return frame
    median = frame.median(axis=1)
    mad = frame.sub(median, axis=0).abs().median(axis=1).replace(0, np.nan)
    clipped = frame.clip(
        lower=median - 3 * mad,
        upper=median + 3 * mad,
        axis=0,
    )
    mean = clipped.mean(axis=1)
    std = clipped.std(axis=1).replace(0, np.nan)
    return clipped.sub(mean, axis=0).div(std, axis=0)


def _monthly_last(frame: pd.DataFrame, index: pd.Index) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(index=index)
    data = frame.copy()
    if isinstance(data.index, pd.PeriodIndex):
        data.index = data.index.asfreq("M")
    else:
        data.index = pd.to_datetime(data.index).to_period("M")
    return data.reindex(index)


def _rolling_beta_vol(data: RiskData) -> tuple[pd.DataFrame, pd.DataFrame]:
    common = data.daily_returns.index.intersection(data.benchmark_daily_returns.index)
    returns = data.daily_returns.reindex(common)
    market = data.benchmark_daily_returns.reindex(common)
    beta_rows: dict[str, pd.Series] = {}
    vol_rows: dict[str, pd.Series] = {}
    for stock in returns.columns:
        series = returns[stock]
        valid = series.notna() & market.notna()
        if valid.sum() < 120:
            continue
        r = series.where(valid)
        m = market.where(valid)
        cov = r.rolling(252, min_periods=120).cov(m)
        var = m.rolling(252, min_periods=120).var()
        beta = cov / var.replace(0, np.nan)
        resid = r - beta * m
        vol = resid.rolling(252, min_periods=120).std() * np.sqrt(252)
        beta_rows[stock] = beta.resample("ME").last()
        vol_rows[stock] = vol.resample("ME").last()
    beta_frame = pd.DataFrame(beta_rows)
    vol_frame = pd.DataFrame(vol_rows)
    beta_frame.index = beta_frame.index.to_period("M")
    vol_frame.index = vol_frame.index.to_period("M")
    return beta_frame, vol_frame


def compute_exposures(
    data: RiskData, *, industry_scheme: str = "g7"
) -> pd.DataFrame:
    """回傳 long panel：date、stock_id、style 曝露與產業虛擬變數。"""
    months = data.monthly_returns.index
    beta, resid_vol = _rolling_beta_vol(data)
    beta = _monthly_last(beta, months)
    resid_vol = _monthly_last(resid_vol, months)

    close = data.monthly_close.reindex(months)
    momentum = close.shift(1) / close.shift(12) - 1.0
    liquidity = np.log1p(data.adv.reindex(months).clip(lower=0))
    size = np.log(data.market_cap.reindex(months).where(data.market_cap > 0))

    pbr = data.valuation.get("pbr")
    per = data.valuation.get("per")
    dividend = data.valuation.get("dividend_yield")
    bp = (1.0 / pbr.replace(0, np.nan)) if pbr is not None else pd.DataFrame(index=months)
    ep = (1.0 / per.where(per > 0)) if per is not None else pd.DataFrame(index=months)
    dy = (dividend / 100.0) if dividend is not None else pd.DataFrame(index=months)
    bp = _monthly_last(bp, months)
    ep = _monthly_last(ep, months)
    dy = _monthly_last(dy, months)
    value_parts = [_cs_z(frame) for frame in (bp, ep, dy) if not frame.empty]
    value = sum(value_parts) / len(value_parts) if value_parts else pd.DataFrame(index=months)

    styles = {
        "beta": _cs_z(beta),
        "momentum": _cs_z(momentum),
        "resid_vol": _cs_z(resid_vol),
        "liquidity": _cs_z(liquidity),
        "value": value,
        "size": _cs_z(size),
    }
    available = [name for name, frame in styles.items() if not frame.empty]
    if not available:
        raise ValueError("沒有可用的 style 曝露")
    panel = pd.concat(
        {name: styles[name].stack() for name in available},
        axis=1,
    ).reset_index()
    panel = panel.rename(columns={"month": "date", "level_0": "date", "level_1": "stock_id"})
    panel["market"] = 1.0
    mapper = INDUSTRY_MAPPERS.get(industry_scheme)
    if mapper is None:
        raise ValueError(f"未知產業分組：{industry_scheme}")
    panel["industry"] = panel["stock_id"].map(data.industry).map(mapper).fillna("其他")
    dummies = pd.get_dummies(panel["industry"], prefix="ind", dtype=float)
    panel = pd.concat([panel, dummies], axis=1)
    return panel.sort_values(["date", "stock_id"]).reset_index(drop=True)
