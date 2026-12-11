"""Vendored CJK font registration for PDF and matplotlib.

The report must render identically on macOS, Linux and Windows.  System CJK
fonts are not guaranteed to exist and ReportLab's built-in CID fonts are not
embedded, so both the PDF and the chart layer use the vendored
``assets/fonts/NotoSansTC-Regular.ttf`` (SIL Open Font License 1.1).

This module only handles font registration; it does not read research data.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from src.config import PROJECT_ROOT

FONT_DIR = PROJECT_ROOT / "assets" / "fonts"
REGULAR_FONT = FONT_DIR / "NotoSansTC-Regular.ttf"
PDF_FONT_NAME = "NotoSansTC"


def font_path() -> Path:
    """Return the vendored regular font path, raising a clear error if missing."""
    if not REGULAR_FONT.is_file():
        raise FileNotFoundError(
            f"找不到內嵌中文字型：{REGULAR_FONT}。"
            "請確認 assets/fonts/NotoSansTC-Regular.ttf 存在（OFL 1.1）。"
        )
    return REGULAR_FONT


@lru_cache(maxsize=1)
def register_pdf_font(name: str = PDF_FONT_NAME) -> str:
    """Register the vendored TrueType font with ReportLab and return its name."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(font_path())))
    return name


@lru_cache(maxsize=1)
def register_matplotlib_font() -> str:
    """Register the vendored font with matplotlib and return its family name."""
    from matplotlib import font_manager

    path = font_path()
    font_manager.fontManager.addfont(str(path))
    return font_manager.FontProperties(fname=str(path)).get_name()
