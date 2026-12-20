#!/usr/bin/env python3
"""Generate a companion Visuals PDF (figures, graphs, tables) with page numbers for audiobooks."""

from __future__ import annotations

import html
import io
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf

PAGE_WIDTH = 612.0   # US Letter
PAGE_HEIGHT = 792.0
MARGIN_X = 48.0
MARGIN_TOP = 54.0
MARGIN_BOTTOM = 54.0
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN_X


@dataclass
class VisualItem:
    uid: str
    chapter_index: int
    chapter_title: str
    kind: str  # "Figure" or "Table"
    label: str  # e.g. "Figure 1" or "Table 1"
    caption: str = ""
    image_bytes: bytes | None = None
    table_html: str | None = None
    source_page: int | None = None
    companion_page: int = 0

    @property
    def marker_token(self) -> str:
        return f"__VISUAL_MARKER_{self.uid}__"

    def spoken_reference(self) -> str:
        if self.companion_page > 0:
            return (
                f"Please see {self.label} in the accompanying PDF, "
                f"chapter {self.chapter_index}, page {self.companion_page}."
            )
        return f"Please see {self.label} in the accompanying PDF, chapter {self.chapter_index}."


def _draw_footer(page: pymupdf.Page, page_num: int, book_title: str) -> None:
    """Draw a clear page number and book title in the page footer."""
    y = PAGE_HEIGHT - 28.0
    page.draw_line(
        pymupdf.Point(MARGIN_X, y - 12),
        pymupdf.Point(PAGE_WIDTH - MARGIN_X, y - 12),
        color=(0.82, 0.82, 0.82),
        width=0.6,
    )
    short_title = book_title if len(book_title) <= 65 else book_title[:62] + "..."
    page.insert_text(
        pymupdf.Point(MARGIN_X, y),
        short_title,
        fontsize=9,
        fontname="helv",
        color=(0.45, 0.45, 0.45),
    )
    page_text = f"Page {page_num}"
    text_w = pymupdf.get_text_length(page_text, fontname="helv", fontsize=10)
    page.insert_text(
        pymupdf.Point(PAGE_WIDTH - MARGIN_X - text_w, y),
        page_text,
        fontsize=10,
        fontname="helv",
        color=(0.15, 0.15, 0.15),
    )


def _draw_chapter_header(page: pymupdf.Page, chapter_index: int, chapter_title: str) -> float:
    """Draw a chapter banner at the top of a page and return the next y coordinate."""
    header = f"Chapter {chapter_index}: {chapter_title}"
    rect = pymupdf.Rect(MARGIN_X, MARGIN_TOP - 10, PAGE_WIDTH - MARGIN_X, MARGIN_TOP + 26)
    page.insert_textbox(
        rect,
        header,
        fontsize=14,
        fontname="hebo",
        color=(0.1, 0.1, 0.1),
    )
    y = MARGIN_TOP + 28
    page.draw_line(
        pymupdf.Point(MARGIN_X, y),
        pymupdf.Point(PAGE_WIDTH - MARGIN_X, y),
        color=(0.25, 0.4, 0.65),
        width=1.2,
    )
    return y + 16


def _image_dimensions(image_bytes: bytes) -> tuple[int, int] | None:
    """Return (width, height) of an image from bytes using PyMuPDF."""
    try:
        pix = pymupdf.Pixmap(image_bytes)
        return pix.width, pix.height
    except Exception:
        return None


def _style_table_html(raw_html: str) -> str:
    """Wrap an EPUB HTML table in clean CSS for PyMuPDF insert_htmlbox."""
    cleaned = re.sub(r"\s+(?:width|height|style|class|href)=([\"']).*?\1", "", raw_html, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+href=[^\s>]+", "", cleaned, flags=re.IGNORECASE)
    return f"""
    <style>
      table {{
        width: 100%;
        border-collapse: collapse;
        font-family: sans-serif;
        font-size: 9pt;
        line-height: 1.3;
      }}
      th, td {{
        border: 0.75pt solid #888888;
        padding: 4pt 6pt;
        text-align: left;
        vertical-align: top;
      }}
      th {{
        background-color: #efefef;
        font-weight: bold;
      }}
    </style>
    {cleaned}
    """


def build_companion_pdf(
    book_title: str,
    author: str,
    visuals: list[VisualItem],
    output_pdf_path: Path,
) -> dict[str, str]:
    """
    Build a companion PDF containing all figures, graphs, and tables grouped by chapter.

    Updates each VisualItem.companion_page in-place and returns a mapping of
    {marker_token: spoken_reference}. If `visuals` is empty, no PDF is written.
    """
    if not visuals:
        return {}

    doc = pymupdf.open()
    toc: list[list] = []

    # Group visuals by chapter in order
    chapters_ordered: list[tuple[int, str, list[VisualItem]]] = []
    seen: dict[int, list[VisualItem]] = {}
    titles: dict[int, str] = {}
    for v in visuals:
        if v.chapter_index not in seen:
            seen[v.chapter_index] = []
            titles[v.chapter_index] = v.chapter_title
            chapters_ordered.append((v.chapter_index, v.chapter_title, seen[v.chapter_index]))
        seen[v.chapter_index].append(v)

    for ch_idx, ch_title, items in chapters_ordered:
        page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        toc.append([1, f"Chapter {ch_idx}: {ch_title}", len(doc)])
        y = _draw_chapter_header(page, ch_idx, ch_title)
        max_y = PAGE_HEIGHT - MARGIN_BOTTOM - 16

        for item in items:
            # Estimate minimum space needed for label + content; start new page if tight
            if y > max_y - 160:
                _draw_footer(page, len(doc), book_title)
                page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
                y = MARGIN_TOP

            # Item title line
            title_line = item.label
            if item.source_page is not None:
                title_line += f"  (Source p.{item.source_page})"
            page.insert_text(
                pymupdf.Point(MARGIN_X, y + 10),
                title_line,
                fontsize=11,
                fontname="hebo",
                color=(0.15, 0.25, 0.45),
            )
            y += 18

            if item.caption:
                cap_rect = pymupdf.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y + 48)
                spare = page.insert_textbox(
                    cap_rect,
                    item.caption,
                    fontsize=9.5,
                    fontname="helv",
                    color=(0.25, 0.25, 0.25),
                )
                used_h = 48 - max(0.0, spare)
                y += max(14.0, used_h + 6.0)

            item.companion_page = len(doc)

            if item.image_bytes:
                dims = _image_dimensions(item.image_bytes)
                if dims:
                    iw, ih = dims
                    avail_h = max(80.0, max_y - y)
                    scale = min(CONTENT_WIDTH / max(1, iw), avail_h / max(1, ih), 1.5)
                    draw_w = iw * scale
                    draw_h = ih * scale
                    x0 = MARGIN_X + (CONTENT_WIDTH - draw_w) / 2.0
                    rect = pymupdf.Rect(x0, y, x0 + draw_w, y + draw_h)
                    try:
                        page.insert_image(rect, stream=item.image_bytes)
                        y += draw_h + 18
                    except Exception:
                        y += 16
                else:
                    y += 16

            elif item.table_html:
                avail_h = max(80.0, max_y - y)
                rect = pymupdf.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y + avail_h)
                styled = _style_table_html(item.table_html)
                spare_h, _scale = page.insert_htmlbox(rect, styled)
                if spare_h < 0 and y > MARGIN_TOP + 60:
                    # Retry on a fresh page if it overflowed
                    _draw_footer(page, len(doc), book_title)
                    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
                    item.companion_page = len(doc)
                    y = MARGIN_TOP
                    page.insert_text(
                        pymupdf.Point(MARGIN_X, y + 10),
                        title_line,
                        fontsize=11,
                        fontname="hebo",
                        color=(0.15, 0.25, 0.45),
                    )
                    y += 18
                    rect = pymupdf.Rect(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, max_y)
                    spare_h, _scale = page.insert_htmlbox(rect, styled)
                used_h = rect.height - max(0.0, spare_h)
                y += used_h + 18

        _draw_footer(page, len(doc), book_title)

    if toc:
        doc.set_toc(toc)
    doc.set_metadata({"title": f"{book_title} - Visuals", "author": author})
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_pdf_path), deflate=True, garbage=3)
    doc.close()

    return {v.marker_token: v.spoken_reference() for v in visuals}
