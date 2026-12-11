"""P0 regression tests: embedded CJK font, freshness, official listing dates."""

from __future__ import annotations

from datetime import date
from io import BytesIO

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate

from src.ingest import official_profile
from src.report import fonts, freshness


def _sample_pdf() -> bytes:
    font = fonts.register_pdf_font()
    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4)
    document.build([Paragraph("台積電 個股研究報告 灣 積 電", ParagraphStyle("x", fontName=font, fontSize=14))])
    return buffer.getvalue()


def test_pdf_embeds_vendored_cjk_font() -> None:
    pdf = _sample_pdf()
    assert b"/FontFile2" in pdf
    assert b"NotoSansTC" in pdf
    assert b"STSong-Light" not in pdf

    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        page = document[0]
        embedded = [item for item in page.get_fonts(full=True) if "NotoSansTC" in str(item[3])]
        assert embedded
        assert embedded[0][1] == "ttf"
        assert embedded[0][0] > 0

        pixmap = page.get_pixmap(dpi=150)
        dark = 0
        samples = pixmap.samples
        for index in range(0, len(samples), pixmap.n):
            pixel = samples[index : index + pixmap.n]
            if min(pixel[:3]) < 160:
                dark += 1
        assert dark > 300


def test_freshness_marks_old_financials_but_not_prices() -> None:
    items = {
        item.key: item
        for item in freshness.evaluate(
            {"price": "2026-12-10", "financials": "2024-12-31"},
            as_of=date(2026, 12, 11),
        )
    }
    assert items["price"].stale is False
    assert items["financials"].stale is True
    assert items["financials"].lag_days == 710


def test_official_profile_parses_roc_dates() -> None:
    frame = official_profile.normalize(
        [
            {
                "公司代號": "2330",
                "公司名稱": "台灣積體電路製造股份有限公司",
                "公司簡稱": "台積電",
                "成立日期": "760221",
                "上市日期": "830905",
            }
        ],
        fetched_at="2026-12-11T00:00:00+08:00",
    )
    row = frame.iloc[0]
    assert row["founded_date"] == "1987-02-21"
    assert row["listing_date"] == "1994-09-05"
    assert row["license"] == "OGDL 1.0"
