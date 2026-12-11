"""Report freshness metadata.

Freshness thresholds are display-only policy, not research parameters.  They
decide whether a report shows a stale-data warning; they never feed a model or
a backtest.

When ``expected_as_of`` is provided, staleness is judged against the expected
availability date (official snapshot date, monthly revenue announcement date,
or quarterly report deadline), not against an arbitrary calendar threshold.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime

import numpy as np

from src.config import PROJECT_ROOT

DEFAULT_THRESHOLDS: dict[str, int] = {
    "price": 2,
    "revenue": 30,
    "flows": 2,
    "valuation": 2,
    "financials": 150,
}

# 月營收以「次月 10 日」為保守可用日；用月起始日算落後會高估約 40 天。
LAG_OFFSET_DAYS: dict[str, int] = {"revenue": 40}

LABELS: dict[str, str] = {
    "price": "日行情",
    "revenue": "月營收",
    "flows": "法人",
    "valuation": "估值",
    "financials": "財報",
}

DAILY_KEYS = {"price", "flows", "valuation"}


@dataclass(frozen=True)
class FreshnessItem:
    """One dataset's observed/expected date and staleness verdict."""

    key: str
    label: str
    as_of: str | None
    expected_as_of: str | None
    lag_days: int | None
    lag_label: str
    threshold_days: int
    stale: bool
    status_note: str = ""


def load_thresholds() -> dict[str, int]:
    """Load display thresholds from ``config/report.yaml`` with defaults."""
    path = PROJECT_ROOT / "config" / "report.yaml"
    if not path.is_file():
        return dict(DEFAULT_THRESHOLDS)
    try:
        import yaml

        payload = json.loads(json.dumps(yaml.safe_load(path.read_text(encoding="utf-8")) or {}))
        values = ((payload.get("report") or {}).get("freshness") or {}).get("thresholds_days") or {}
        return {**DEFAULT_THRESHOLDS, **{str(key): int(value) for key, value in values.items()}}
    except (OSError, ValueError, TypeError):
        return dict(DEFAULT_THRESHOLDS)


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value)[:10]).date()
    except ValueError:
        return None


def _month_lag(observed: date, expected: date) -> int:
    return max(0, (expected.year - observed.year) * 12 + (expected.month - observed.month))


def evaluate(
    dataset_as_of: Mapping[str, str | None],
    *,
    as_of: date | None = None,
    thresholds: Mapping[str, int] | None = None,
    expected_as_of: Mapping[str, str | None] | None = None,
) -> list[FreshnessItem]:
    """Return one freshness item per known dataset, in stable display order."""
    today = as_of or date.today()
    limits = dict(thresholds or load_thresholds())
    expected_map = expected_as_of or {}
    items: list[FreshnessItem] = []
    for key, label in LABELS.items():
        observed = _parse_date(dataset_as_of.get(key))
        expected = _parse_date(expected_map.get(key))
        lag = max(0, (today - observed).days - LAG_OFFSET_DAYS.get(key, 0)) if observed else None
        threshold = int(limits.get(key, DEFAULT_THRESHOLDS.get(key, 2)))

        if observed and expected:
            if key == "revenue":
                lag_label = f"{_month_lag(observed, expected)} 個月"
            elif key in DAILY_KEYS:
                trading_days = int(np.busday_count(observed, expected)) if observed < expected else 0
                lag_label = f"{trading_days} 交易日"
            else:
                lag_label = f"{max(0, (expected - observed).days)} 天"
            stale = observed < expected
            status_note = (
                "來源上限"
                if observed == expected and expected < today
                else ("預期公告日" if key == "revenue" else "季報期限" if key == "financials" else "官方快照")
            )
        else:
            lag_label = f"{lag} 天" if lag is not None else "—"
            stale = lag is not None and lag > threshold
            status_note = ""

        items.append(
            FreshnessItem(
                key=key,
                label=label,
                as_of=observed.isoformat() if observed else None,
                expected_as_of=expected.isoformat() if expected else None,
                lag_days=lag,
                lag_label=lag_label,
                threshold_days=threshold,
                stale=stale,
                status_note=status_note,
            )
        )
    return items
