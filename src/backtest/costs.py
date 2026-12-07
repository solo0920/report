"""台股交易成本模型（手續費、證交稅、滑價）。

成本參數全部讀自 `costs` 區段。Pilot 因為沒有可靠的歷史市值，使用
60 日均成交金額（ADV）分級的滑價；若提供市值則仍可使用市值級距。
未設定對應級距時會拋出 `ConfigMissingValue`，不得以 0 成本悄悄回測。
"""

from __future__ import annotations

from src.config import Config, ConfigError, ConfigMissingValue


def slippage_bps(market_cap_twd: float, cfg: Config) -> float:
    """依市值回傳單邊滑價（bps）。"""
    return _tier_bps(
        cfg.require("costs.slippage.tiers"),
        market_cap_twd,
        cap_key="max_market_cap_twd",
        label="市值",
    )


def adv_slippage_bps(adv_twd: float, cfg: Config) -> float:
    """依 60 日均成交金額回傳單邊滑價（bps）。"""
    return _tier_bps(
        cfg.require("costs.slippage.adv_tiers"),
        adv_twd,
        cap_key="max_adv_twd",
        label="ADV",
    )


def _tier_bps(
    tiers: list[dict[str, float | None]], size: float, *, cap_key: str, label: str
) -> float:
    if not tiers:
        raise ConfigMissingValue(
            f"costs.slippage.{'adv_' if cap_key == 'max_adv_twd' else ''}tiers 尚未設定（Q3）"
        )

    previous_cap = -1.0
    saw_open_ended = False
    for tier in tiers:
        max_cap = tier.get(cap_key)
        if tier.get("bps") is None:
            raise ConfigMissingValue("costs.slippage 的 bps 尚未設定（Q3）")
        if saw_open_ended:
            raise ConfigError(f"costs.slippage 的 {cap_key}=null 級距必須是最後一級")
        if max_cap is None:
            saw_open_ended = True
            continue
        if float(max_cap) <= previous_cap:
            raise ConfigError(f"costs.slippage 必須依{label}由小到大排列")
        previous_cap = float(max_cap)

    for tier in tiers:
        max_cap = tier.get(cap_key)
        if max_cap is None or size <= float(max_cap):
            return float(tier["bps"])
    raise ConfigError(f"{label} {size:,.0f} 超出滑價級距，請補上最後一級（max = null）")


def trade_cost(
    value_twd: float,
    *,
    is_buy: bool,
    cfg: Config,
    market_cap_twd: float | None = None,
    adv_twd: float | None = None,
) -> float:
    """計算單邊交易成本（TWD）。

    輸入：成交金額、買賣方向、市值或 60 日均成交金額（決定滑價級距）。
    輸出：手續費 + 證交稅（僅賣出）+ 滑價。

    手續費 = max(成交金額 × 費率 × 折扣, 最低手續費)，雙邊收取；
    證交稅 = 成交金額 × 稅率，僅賣出；滑價 = 成交金額 × bps / 10000。
    """
    if value_twd < 0:
        raise ValueError("value_twd 不可為負")
    if value_twd == 0:
        return 0.0
    if adv_twd is None and market_cap_twd is None:
        raise ValueError("trade_cost 需要 market_cap_twd 或 adv_twd 以決定滑價級距")

    fee_rate = float(cfg.require("costs.fee_rate"))
    fee_discount = float(cfg.require("costs.fee_discount"))
    min_fee = float(cfg.require("costs.min_fee_twd"))
    tax_rate = float(cfg.require("costs.tax_rate"))

    fee = max(value_twd * fee_rate * fee_discount, min_fee)
    tax = 0.0 if is_buy else value_twd * tax_rate
    bps = adv_slippage_bps(adv_twd, cfg) if adv_twd is not None else slippage_bps(market_cap_twd or 0.0, cfg)
    slippage = value_twd * bps / 10_000.0
    return fee + tax + slippage
