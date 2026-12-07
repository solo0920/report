"""設定檔載入與驗證。

所有研究參數都放在 `config/main.yaml`，程式內不得寫死（AGENTS.md 規則 4）。
值為 null 的參數視為「尚未決策」，取用時會拋出 `ConfigMissingValue`，
以免在未定案的情況下悄悄產生研究結果（規則 7）。
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "main.yaml"

# 預先登記的穩健性版本固定為 R1–R8（SPEC.md 第 6 節）
ROBUSTNESS_IDS: tuple[str, ...] = tuple(f"R{i}" for i in range(1, 9))

_MISSING = object()

_REQUIRED_SECTIONS = (
    "project",
    "paths",
    "sample",
    "data",
    "surp",
    "events",
    "universe",
    "liquidity",
    "costs",
    "chips",
    "backtest",
    "research",
    "inference",
    "data_quality",
    "environments",
    "robustness",
)


class ConfigError(ValueError):
    """設定檔結構或取值錯誤。"""


class ConfigMissingValue(ConfigError):
    """設定值為 null，代表該研究決策尚未完成。"""


class Config:
    """唯讀的設定物件，支援以點號路徑取值（例如 `surp.sigma_floor`）。"""

    def __init__(self, data: dict[str, Any], path: Path | None = None) -> None:
        if not isinstance(data, dict):
            raise ConfigError("設定檔最外層必須是 mapping")
        self._data = data
        self.path = path
        _validate_structure(data)

    def get(self, dotted: str, default: Any = _MISSING) -> Any:
        """以 `a.b.c` 形式取值；找不到且未給 default 時拋錯。"""
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                if default is _MISSING:
                    raise ConfigError(f"缺少設定：{dotted}")
                return default
            node = node[part]
        return node

    def require(self, dotted: str) -> Any:
        """取值並要求非 null；null 代表決策未完成（docs/open_questions.md）。"""
        value = self.get(dotted)
        if value is None:
            raise ConfigMissingValue(
                f"設定 {dotted} 尚未決定（值為 null）；"
                "請先完成 docs/open_questions.md 中的對應決策"
            )
        return value

    def resolve_path(self, dotted: str) -> Path:
        """將設定中的相對路徑解析為專案根目錄下的絕對路徑。"""
        path = Path(str(self.require(dotted))).expanduser()
        return path if path.is_absolute() else PROJECT_ROOT / path

    def with_overrides(self, overrides: dict[str, Any]) -> Config:
        """回傳套用點號路徑覆寫後的新 Config，用於穩健性版本與測試。"""
        data = copy.deepcopy(self._data)
        for dotted, value in overrides.items():
            _set_dotted(data, dotted, value)
        return Config(data, self.path)

    @property
    def raw(self) -> dict[str, Any]:
        """原始設定內容（深拷貝，避免外部修改）。"""
        return copy.deepcopy(self._data)


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> Config:
    """載入並驗證 YAML 設定檔。"""
    resolved = Path(path)
    if not resolved.is_absolute():
        resolved = PROJECT_ROOT / resolved
    with resolved.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return Config(data, resolved)


def _set_dotted(data: dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    node = data
    for part in parts[:-1]:
        child = node.get(part)
        if not isinstance(child, dict):
            raise ConfigError(f"無法覆寫不存在的設定區段：{dotted}")
        node = child
    node[parts[-1]] = value


def _validate_structure(data: dict[str, Any]) -> None:
    missing = [section for section in _REQUIRED_SECTIONS if section not in data]
    if missing:
        raise ConfigError(f"設定檔缺少區段：{', '.join(missing)}")

    robustness = data["robustness"]
    if not isinstance(robustness, dict):
        raise ConfigError("robustness 必須是 mapping")
    if set(robustness) != set(ROBUSTNESS_IDS) or len(robustness) != len(ROBUSTNESS_IDS):
        raise ConfigError(
            "robustness 必須恰為預先登記的 R1–R8；"
            f"目前為 {sorted(robustness)}（不得新增或刪除版本）"
        )
    if any(not isinstance(overrides, dict) for overrides in robustness.values()):
        raise ConfigError("robustness 的每個版本都必須是參數覆寫 mapping")

    sample = data["sample"]
    if not (
        str(sample["in_sample_start"])
        <= str(sample["in_sample_end"])
        < str(sample["out_sample_start"])
    ):
        raise ConfigError(
            "樣本切分順序錯誤：需 in_sample_start <= in_sample_end < out_sample_start"
        )

    winsor = data["surp"]["winsor_quantiles"]
    if not (isinstance(winsor, list) and len(winsor) == 2 and 0.0 <= winsor[0] < winsor[1] <= 1.0):
        raise ConfigError("surp.winsor_quantiles 必須是 [下界, 上界] 且 0 <= 下界 < 上界 <= 1")

    for key in ("yoy_lag_months", "expectation_months", "sigma_window"):
        value = data["surp"][key]
        if not isinstance(value, int) or value <= 0:
            raise ConfigError(f"surp.{key} 必須是正整數")
    if int(data["surp"]["sigma_ddof"]) < 0:
        raise ConfigError("surp.sigma_ddof 不可為負")
    if str(data["surp"].get("revenue_basis", "monthly")) not in {"monthly", "cumulative"}:
        raise ConfigError("surp.revenue_basis 必須是 monthly 或 cumulative")
    for key in ("sigma_exclude_jan_feb", "combine_jan_feb"):
        if not isinstance(data["surp"].get(key, False), bool):
            raise ConfigError(f"surp.{key} 必須是布林值")

    if not 1 <= int(data["events"]["conservative_entry_day"]) <= 31:
        raise ConfigError("events.conservative_entry_day 必須介於 1–31")
    if not bool(data["events"]["skip_if_open_limit_up"]):
        raise ConfigError("events.skip_if_open_limit_up 必須為 true（開盤鎖漲停不可成交）")

    if not bool(data["universe"]["include_delisted"]):
        raise ConfigError("universe.include_delisted 必須為 true（避免生存者偏誤）")

    if not 0.0 < float(data["liquidity"]["position_cap_pct_of_adv"]) <= 1.0:
        raise ConfigError("liquidity.position_cap_pct_of_adv 必須介於 (0, 1]")

    if not str(data["data"]["start_date"]) < str(data["data"]["end_date"]):
        raise ConfigError("data.start_date 必須早於 data.end_date")
    if float(data["data"]["request_interval_seconds"]) < 0.0:
        raise ConfigError("data.request_interval_seconds 不可為負")
    if int(data["research"]["portfolio_value_twd"]) <= 0:
        raise ConfigError("research.portfolio_value_twd 必須為正數")

    costs = data["costs"]
    if not 0.0 <= float(costs["fee_rate"]) < 1.0:
        raise ConfigError("costs.fee_rate 必須介於 [0, 1)")
    if not 0.0 < float(costs["fee_discount"]) <= 1.0:
        raise ConfigError("costs.fee_discount 必須介於 (0, 1]")
    if not 0.0 <= float(costs["tax_rate"]) < 1.0:
        raise ConfigError("costs.tax_rate 必須介於 [0, 1)")
    if float(costs["min_fee_twd"]) < 0.0:
        raise ConfigError("costs.min_fee_twd 不可為負")

    investors = data["chips"]["investors"]
    if not isinstance(investors, list) or not investors:
        raise ConfigError("chips.investors 必須是非空列表")

    windows = data["chips"]["pre_windows_trading_days"]
    if not isinstance(windows, dict) or not windows:
        raise ConfigError("chips.pre_windows_trading_days 必須是非空 mapping")
    if any(not isinstance(days, int) or days <= 0 for days in windows.values()):
        raise ConfigError("chips 時窗必須是正整數（交易日）")
    if not isinstance(data["chips"]["post_entry_day"], bool):
        raise ConfigError("chips.post_entry_day 必須是布林值")

    if float(data["data_quality"]["max_abs_daily_return"]) <= 0.0:
        raise ConfigError("data_quality.max_abs_daily_return 必須為正數")
