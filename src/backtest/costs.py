"""台股交易成本模型（手續費、證交稅、滑價）。

成本參數全部讀自 `costs` 區段；滑價分級（D3）未設定時會拋出
`ConfigMissingValue`，不得以 0 成本悄悄回測。
"""

from __future__ import annotations

from src.config import Config, ConfigError, ConfigMissingValue


def slippage_bps(market_cap_twd: float, cfg: Config) -> float:
    """依市值回傳滑價（bps）。

    級距格式為由小到大的 `costs.slippage.tiers`：
        - {max_market_cap_twd: 5_000_000_000, bps: 30}
        - {max_market_cap_twd: null, bps: 10}   # 最後一級 max 為 null
    """
    tiers = cfg.require("costs.slippage.tiers")
    if not tiers:
        raise ConfigMissingValue(
            "costs.slippage.tiers 尚未設定（D3）；請見 docs/open_questions.md Q3"
        )

    # 先驗證級距；即使查詢的市值落在前面的級距，也不允許未排序的設定通過。
    previous_cap = -1.0
    saw_open_ended = False
    for tier in tiers:
        max_cap = tier.get("max_market_cap_twd")
        if tier.get("bps") is None:
            raise ConfigMissingValue("costs.slippage.tiers 的 bps 尚未設定（D3）")
        if saw_open_ended:
            raise ConfigError("costs.slippage.tiers 的 max = null 級距必須是最後一級")
        if max_cap is None:
            saw_open_ended = True
            continue
        if float(max_cap) <= previous_cap:
            raise ConfigError("costs.slippage.tiers 必須依市值由小到大排列")
        previous_cap = float(max_cap)

    for tier in tiers:
        max_cap = tier.get("max_market_cap_twd")
        if max_cap is None or market_cap_twd <= float(max_cap):
            return float(tier["bps"])
    raise ConfigError(f"市值 {market_cap_twd:,.0f} 超出滑價級距，請補上最後一級（max = null）")


def trade_cost(
    value_twd: float,
    *,
    is_buy: bool,
    market_cap_twd: float,
    cfg: Config,
) -> float:
    """計算單邊交易成本（TWD）。

    輸入：成交金額、買賣方向、當日市值（決定滑價級距）。
    輸出：手續費 + 證交稅（僅賣出）+ 滑價。

    手續費 = max(成交金額 × 費率 × 折扣, 最低手續費)，雙邊收取；
    證交稅 = 成交金額 × 稅率，僅賣出；滑價 = 成交金額 × bps / 10000。
    """
    if value_twd < 0:
        raise ValueError("value_twd 不可為負")
    if value_twd == 0:
        return 0.0

    fee_rate = float(cfg.require("costs.fee_rate"))
    fee_discount = float(cfg.require("costs.fee_discount"))
    min_fee = float(cfg.require("costs.min_fee_twd"))
    tax_rate = float(cfg.require("costs.tax_rate"))

    fee = max(value_twd * fee_rate * fee_discount, min_fee)
    tax = 0.0 if is_buy else value_twd * tax_rate
    slippage = value_twd * slippage_bps(market_cap_twd, cfg) / 10_000.0
    return fee + tax + slippage
