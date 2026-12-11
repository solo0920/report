"""Tier-1 demo card: forbidden-field scan and one-page PDF."""

from __future__ import annotations

import pymupdf
import pytest

from src.report import demo_one_pager


def test_demo_safe_rejects_forbidden_key() -> None:
    with pytest.raises(ValueError):
        demo_one_pager.assert_demo_safe({"stock_id": "2330", "revenue": 1})
    demo_one_pager.assert_demo_safe({"stock_id": "2330", "q5_contribution": 0.1})


def test_demo_card_has_no_forbidden_fields_and_is_one_page() -> None:
    payload = demo_one_pager.build_payload("2330", "pilot_v1_method")
    demo_one_pager.assert_demo_safe(payload)
    assert payload["demo_tier"] == 1

    pdf = demo_one_pager.render_pdf(payload)
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        assert document.page_count == 1
        text = document[0].get_text()
        assert "DEMO" in text
        assert "Tier 1" in text
        assert "原始價格" in text
