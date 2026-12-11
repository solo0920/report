"""Peer-table extreme-return flag."""

from __future__ import annotations

from src.web.stock_report import _extreme_return, _low_liquidity


def test_extreme_return_threshold() -> None:
    assert _extreme_return(1.5, 1.5) is True
    assert _extreme_return(-1.9, 1.5) is True
    assert _extreme_return(1.49, 1.5) is False
    assert _extreme_return(None, 1.5) is False


def test_low_liquidity_threshold() -> None:
    assert _low_liquidity(99_000_000, 1e8) is True
    assert _low_liquidity(100_000_000, 1e8) is False
    assert _low_liquidity(None, 1e8) is False
