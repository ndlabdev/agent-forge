"""Render a run's result (a Deep Research report or any markdown answer) as PDF.

markdown-it-py turns the markdown into simple HTML; fpdf2 lays it out. Both
are pure Python — no browser or system rendering stack. The only system
dependency is a Unicode TrueType font (Vietnamese needs full Latin Extended
coverage): DejaVu Sans, installed in the image (fonts-dejavu-core), or the
path in PDF_FONT_PATH / PDF_FONT_BOLD_PATH.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone

_REGULAR_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",  # macOS dev machines
)
_BOLD_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
MAX_PDF_SOURCE_CHARS = 200_000


class PdfUnavailable(RuntimeError):
    """No Unicode font to render with (install fonts-dejavu-core)."""


def _font_paths() -> tuple[str, str | None]:
    from app.config import get_settings
    s = get_settings()
    regular = s.PDF_FONT_PATH or next((p for p in _REGULAR_CANDIDATES if os.path.exists(p)), "")
    if not regular or not os.path.exists(regular):
        raise PdfUnavailable("No Unicode font for PDF export — install fonts-dejavu-core or set PDF_FONT_PATH")
    bold = s.PDF_FONT_BOLD_PATH or next((p for p in _BOLD_CANDIDATES if os.path.exists(p)), None)
    return regular, (bold if bold and os.path.exists(bold) else None)


def _html(markdown_text: str) -> str:
    from markdown_it import MarkdownIt

    md = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table").enable("strikethrough")
    html = md.render(markdown_text[:MAX_PDF_SOURCE_CHARS])
    # fpdf2's HTML subset: no <code> styling inside paragraphs, no <del>.
    html = re.sub(r"</?(del|s)>", "", html)
    # Citation markers read better slightly set apart.
    return html


def render_pdf(markdown_text: str, *, title: str, subtitle: str = "") -> bytes:
    from fpdf import FPDF

    regular, bold = _font_paths()

    class _Doc(FPDF):
        def footer(self) -> None:
            self.set_y(-12)
            self.set_font("Body", size=8)
            self.set_text_color(130, 130, 130)
            self.cell(0, 8, f"{self.page_no()}", align="C")

    pdf = _Doc(format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.set_margins(18, 16, 18)
    pdf.add_font("Body", "", regular)
    pdf.add_font("Body", "B", bold or regular)
    pdf.add_font("Body", "I", regular)
    pdf.add_font("Body", "BI", bold or regular)
    pdf.set_title(title[:200])
    pdf.set_creator("AgentForge")
    pdf.add_page()

    pdf.set_font("Body", "B", 16)
    # new_x/new_y: fpdf2 otherwise leaves the cursor at the right margin.
    pdf.multi_cell(0, 8, title[:300], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Body", size=9)
    pdf.set_text_color(110, 110, 110)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pdf.multi_cell(0, 5, f"{subtitle} · exported {stamp}" if subtitle else f"Exported {stamp}",
                   new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(3)

    body = markdown_text
    # The report's own "# Title" line is already the PDF heading.
    body = re.sub(r"\A\s*# [^\n]*\n", "", body)
    pdf.set_font("Body", size=10.5)
    from fpdf.fonts import TextStyle
    heading = "#1f2937"
    pdf.write_html(
        _html(body),
        font_family="Body",
        ul_bullet_char="•",
        li_prefix_color=(110, 110, 110),
        table_line_separators=True,
        tag_styles={
            "h1": TextStyle(font_family="Body", font_style="B", font_size_pt=15, color=heading, t_margin=6, b_margin=3),
            "h2": TextStyle(font_family="Body", font_style="B", font_size_pt=13.5, color="#0f766e", t_margin=6, b_margin=2),
            "h3": TextStyle(font_family="Body", font_style="B", font_size_pt=11.5, color=heading, t_margin=4, b_margin=1),
            "h4": TextStyle(font_family="Body", font_style="B", font_size_pt=10.5, color=heading, t_margin=3, b_margin=1),
            "a": TextStyle(color="#0f766e", underline=True),
        },
    )
    return bytes(pdf.output())
