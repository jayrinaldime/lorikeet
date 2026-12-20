#!/usr/bin/env python3
"""Convert a PDF book or document into per-chapter MP3 audiobook files using local Kokoro-82M."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pymupdf
from audiobook_base import (
    ALL_VOICES,
    AVG_WORDS_PER_MIN,
    SAMPLE_RATE,
    VOICES,
    WAV_FLUSH_SAMPLES,
    BookData,
    Chapter,
    add_common_args,
    encode_mp3,
    format_duration,
    normalize_tts_text,
    parse_selection,
    print_chapters,
    print_voices,
    run_conversion,
    sanitize_filename,
    split_into_chunks,
    synthesize_chapter_to_wav,
)
from companion_pdf import VisualItem

DEFAULT_PAGES_PER_CHAPTER = 20

_LIGATURES = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
    }
)

_PAGE_NUM_RE = re.compile(
    r"^(?:[-–—•·\s]*(?:page\s*)?(?:\d+|[ivxlcdm]+)[-–—•·\s]*)$",
    re.IGNORECASE,
)

__all__ = [
    "ALL_VOICES",
    "AVG_WORDS_PER_MIN",
    "DEFAULT_PAGES_PER_CHAPTER",
    "SAMPLE_RATE",
    "VOICES",
    "WAV_FLUSH_SAMPLES",
    "BookData",
    "Chapter",
    "build_parser",
    "encode_mp3",
    "format_duration",
    "main",
    "parse_pdf",
    "parse_selection",
    "print_chapters",
    "print_voices",
    "sanitize_filename",
    "split_into_chunks",
    "synthesize_chapter_to_wav",
]


# ---------- PDF parsing & text cleanup ----------


def _clean_text(text: str) -> str:
    """Normalize PDF artifacts, whitespace, and punctuation for natural TTS."""
    text = text.translate(_LIGATURES)
    # Normalize various Unicode spaces (NBSP, thin space, en/em space, etc.)
    text = re.sub(r"[\xa0\u2000-\u200a\u202f\u205f\u3000]", " ", text)
    # De-hyphenate words split across line breaks
    text = re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", text)
    # Join remaining line wraps inside a paragraph block
    text = text.replace("\n", " ")
    return normalize_tts_text(text)


def _is_standalone_page_number(
    text: str, y0: float, y1: float, page_height: float
) -> bool:
    """Detect stray page numbers sitting in the top or bottom 8% margin."""
    if page_height <= 0:
        return False
    in_header = y1 <= page_height * 0.08
    in_footer = y0 >= page_height * 0.92
    if not (in_header or in_footer):
        return False
    stripped = text.strip()
    return len(stripped) <= 20 and bool(_PAGE_NUM_RE.match(stripped))


def _rect_contains_center(outer: pymupdf.Rect, inner: pymupdf.Rect) -> bool:
    cx = (inner.x0 + inner.x1) / 2.0
    cy = (inner.y0 + inner.y1) / 2.0
    return outer.x0 <= cx <= outer.x1 and outer.y0 <= cy <= outer.y1


def _extract_page_elements(
    page: pymupdf.Page,
    page_num: int,
    chapter_index: int,
    chapter_title: str,
    fig_counter: list[int],
    tbl_counter: list[int],
    margin_top: float = 0.0,
    margin_bottom: float = 0.0,
    extract_visuals: bool = True,
) -> tuple[list[str], list[VisualItem]]:
    """Extract cleaned paragraphs plus figures/tables in reading order from a PDF page."""
    page_height = page.rect.height
    blocks = page.get_text("blocks", sort=True)

    table_rects: list[pymupdf.Rect] = []
    image_rects: list[pymupdf.Rect] = []

    if extract_visuals:
        try:
            for tbl in page.find_tables().tables:
                r = pymupdf.Rect(tbl.bbox)
                if r.width >= 60 and r.height >= 35:
                    table_rects.append(r)
        except Exception:
            pass

        seen_xrefs: set[int] = set()
        for img_info in page.get_images(full=True):
            xref = img_info[0]
            if xref in seen_xrefs:
                continue
            seen_xrefs.add(xref)
            try:
                for r in page.get_image_rects(xref):
                    if r.width < 60 or r.height < 60:
                        continue
                    if margin_top > 0 and r.y1 <= margin_top:
                        continue
                    if margin_bottom > 0 and r.y0 >= page_height - margin_bottom:
                        continue
                    if any(_rect_contains_center(tr, r) for tr in table_rects):
                        continue
                    image_rects.append(r)
            except Exception:
                pass

    # Build ordered stream of (y0, x0, kind, payload)
    items: list[tuple[float, float, str, object]] = []

    for r in table_rects:
        items.append((r.y0, r.x0, "table", r))
    for r in image_rects:
        items.append((r.y0, r.x0, "image", r))

    for block in blocks:
        x0, y0, x1, y1, raw_text, _block_no, block_type = block
        if block_type != 0:
            continue
        if margin_top > 0 and y1 <= margin_top:
            continue
        if margin_bottom > 0 and y0 >= page_height - margin_bottom:
            continue
        if _is_standalone_page_number(raw_text, y0, y1, page_height):
            continue
        b_rect = pymupdf.Rect(x0, y0, x1, y1)
        if any(_rect_contains_center(tr, b_rect) for tr in table_rects):
            continue
        cleaned = _clean_text(raw_text)
        if cleaned:
            items.append((y0, x0, "text", cleaned))

    items.sort(key=lambda it: (round(it[0] / 12.0), it[1]))

    paragraphs: list[str] = []
    visuals: list[VisualItem] = []

    for _y0, _x0, kind, payload in items:
        if kind == "text":
            paragraphs.append(payload)  # type: ignore[arg-type]
        elif kind == "table":
            r = payload  # type: ignore[assignment]
            try:
                clip = (r + (-4, -4, 4, 4)) & page.rect
                png_bytes = page.get_pixmap(clip=clip, dpi=180, alpha=False).tobytes(
                    "png"
                )
            except Exception:
                continue
            tbl_counter[0] += 1
            v = VisualItem(
                uid=f"ch{chapter_index}_tbl{tbl_counter[0]}",
                chapter_index=chapter_index,
                chapter_title=chapter_title,
                kind="Table",
                label=f"Table {tbl_counter[0]}",
                image_bytes=png_bytes,
                source_page=page_num,
            )
            visuals.append(v)
            paragraphs.append(v.marker_token)
        elif kind == "image":
            r = payload  # type: ignore[assignment]
            try:
                clip = (r + (-4, -4, 4, 4)) & page.rect
                png_bytes = page.get_pixmap(clip=clip, dpi=180, alpha=False).tobytes(
                    "png"
                )
            except Exception:
                continue
            fig_counter[0] += 1
            v = VisualItem(
                uid=f"ch{chapter_index}_fig{fig_counter[0]}",
                chapter_index=chapter_index,
                chapter_title=chapter_title,
                kind="Figure",
                label=f"Figure {fig_counter[0]}",
                image_bytes=png_bytes,
                source_page=page_num,
            )
            visuals.append(v)
            paragraphs.append(v.marker_token)

    return paragraphs, visuals


def _merge_cross_page_paragraphs(page_para_lists: list[list[str]]) -> list[str]:
    """Merge paragraphs that were split across a PDF page break."""
    merged: list[str] = []
    terminal_chars = (".", "!", "?", ":", '"', "'", "”", "’", ")", "]")

    for page_paras in page_para_lists:
        for i, para in enumerate(page_paras):
            if (
                i == 0
                and merged
                and not merged[-1].endswith(terminal_chars)
                and (para[0].islower() or para[0] in ("(", ",", ";"))
            ):
                if (
                    merged[-1].endswith("-")
                    and len(merged[-1]) >= 2
                    and merged[-1][-2].isalpha()
                    and para[0].islower()
                ):
                    merged[-1] = merged[-1][:-1] + para
                else:
                    merged[-1] = f"{merged[-1]} {para}"
            else:
                merged.append(para)

    return merged


def _extract_cover(doc: pymupdf.Document) -> tuple[bytes | None, str]:
    """Render the first page as a JPEG cover image."""
    if len(doc) == 0:
        return None, ".jpg"
    try:
        pix = doc[0].get_pixmap(dpi=150, alpha=False)
        return pix.tobytes("jpeg"), ".jpg"
    except Exception:
        return None, ".jpg"


def _build_toc_ranges(
    toc: list[list],
    total_pages: int,
    toc_level: int | None,
) -> list[tuple[str, int, int]]:
    """Convert PDF TOC entries into (title, start_page, end_page) 1-indexed tuples."""
    if not toc:
        return []

    if toc_level is not None:
        selected_level = toc_level
    else:
        # Pick the shallowest level that has at least 2 entries (handles single-root TOCs)
        levels = sorted({entry[0] for entry in toc if entry[2] >= 1})
        selected_level = levels[0] if levels else 1
        for lvl in levels:
            if sum(1 for e in toc if e[0] == lvl and e[2] >= 1) >= 2:
                selected_level = lvl
                break

    entries: list[tuple[str, int]] = []
    for level, title, page in toc:
        if level <= selected_level and 1 <= page <= total_pages:
            clean_title = _clean_text(title) or f"Page {page}"
            # Avoid duplicate consecutive entries pointing to the exact same page
            if entries and entries[-1][1] == page:
                if level == selected_level:
                    entries[-1] = (clean_title, page)
                continue
            entries.append((clean_title, page))

    if not entries:
        return []

    ranges: list[tuple[str, int, int]] = []
    for i, (title, start_p) in enumerate(entries):
        if i + 1 < len(entries):
            next_start = entries[i + 1][1]
            end_p = max(start_p, next_start - 1)
        else:
            end_p = total_pages
        ranges.append((title, start_p, end_p))

    return ranges


def _build_page_chunk_ranges(
    total_pages: int, pages_per_chapter: int
) -> list[tuple[str, int, int]]:
    """Split a PDF into fixed-size page chunks."""
    ranges: list[tuple[str, int, int]] = []
    for start_p in range(1, total_pages + 1, pages_per_chapter):
        end_p = min(total_pages, start_p + pages_per_chapter - 1)
        title = f"Page {start_p}" if start_p == end_p else f"Pages {start_p}-{end_p}"
        ranges.append((title, start_p, end_p))
    return ranges


def parse_pdf(
    pdf_path: Path,
    toc_level: int | None = None,
    pages_per_chapter: int | None = None,
    page_spec: str | None = None,
    margin_top: float = 0.0,
    margin_bottom: float = 0.0,
    include_cover: bool = True,
    extract_visuals: bool = True,
) -> BookData:
    """Parse a PDF file into metadata, cover art, and ordered chapters."""
    with pymupdf.open(str(pdf_path)) as doc:
        total_pages = len(doc)
        if total_pages == 0:
            raise ValueError("PDF has 0 pages.")

        meta = doc.metadata or {}
        title = _clean_text(meta.get("title") or "") or pdf_path.stem
        author = _clean_text(meta.get("author") or "") or "Unknown Author"
        cover_bytes, cover_ext = (
            _extract_cover(doc) if include_cover else (None, ".jpg")
        )

        # Decide how to partition pages into chapters
        if page_spec:
            selected_ranges = parse_selection(page_spec, total_pages, unit_name="Page")
            section_ranges: list[tuple[str, int, int]] = []
            for start_p, end_p in selected_ranges:
                if pages_per_chapter and (end_p - start_p + 1) > pages_per_chapter:
                    for s in range(start_p, end_p + 1, pages_per_chapter):
                        e = min(end_p, s + pages_per_chapter - 1)
                        lbl = f"Page {s}" if s == e else f"Pages {s}-{e}"
                        section_ranges.append((lbl, s, e))
                else:
                    lbl = (
                        f"Page {start_p}"
                        if start_p == end_p
                        else f"Pages {start_p}-{end_p}"
                    )
                    section_ranges.append((lbl, start_p, end_p))
        elif pages_per_chapter is not None:
            section_ranges = _build_page_chunk_ranges(total_pages, pages_per_chapter)
        else:
            toc = doc.get_toc()
            section_ranges = _build_toc_ranges(toc, total_pages, toc_level=toc_level)
            if not section_ranges:
                section_ranges = _build_page_chunk_ranges(
                    total_pages, DEFAULT_PAGES_PER_CHAPTER
                )

        chapters: list[Chapter] = []
        for ch_title, start_p, end_p in section_ranges:
            ch_idx = len(chapters) + 1
            fig_counter = [0]
            tbl_counter = [0]
            page_para_lists: list[list[str]] = []
            ch_visuals: list[VisualItem] = []

            for p in range(start_p, end_p + 1):
                paras, visuals = _extract_page_elements(
                    doc[p - 1],
                    page_num=p,
                    chapter_index=ch_idx,
                    chapter_title=ch_title,
                    fig_counter=fig_counter,
                    tbl_counter=tbl_counter,
                    margin_top=margin_top,
                    margin_bottom=margin_bottom,
                    extract_visuals=extract_visuals,
                )
                page_para_lists.append(paras)
                ch_visuals.extend(visuals)

            paragraphs = _merge_cross_page_paragraphs(page_para_lists)
            word_count = sum(
                len(p.split())
                for p in paragraphs
                if not p.startswith("__VISUAL_MARKER_")
            )
            if word_count < 3 and not ch_visuals:
                continue

            chapters.append(
                Chapter(
                    index=ch_idx,
                    title=ch_title,
                    paragraphs=paragraphs,
                    start_page=start_p,
                    end_page=end_p,
                    visuals=ch_visuals,
                )
            )

    return BookData(
        title=title,
        author=author,
        total_pages=total_pages,
        chapters=chapters,
        cover_bytes=cover_bytes,
        cover_ext=cover_ext,
    )


# ---------- CLI ----------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pdf2audio",
        description="Convert a PDF into per-chapter MP3 audiobook files using Kokoro-82M.",
    )
    p.add_argument("pdf", nargs="?", type=Path, help="Path to the .pdf file")
    p.add_argument(
        "-p",
        "--pages",
        help="Specific pages to convert, e.g. '38-60' or '1-5,10-15' (1-indexed)",
    )
    p.add_argument(
        "--toc-level",
        type=int,
        help="Max PDF bookmark/TOC depth for chapter splitting (default: auto)",
    )
    p.add_argument(
        "--pages-per-chapter",
        type=int,
        help=f"Split into fixed N-page chapters instead of TOC (fallback default when no TOC: {DEFAULT_PAGES_PER_CHAPTER})",
    )
    p.add_argument(
        "--margin-top",
        type=float,
        default=0.0,
        help="Skip text within top N points (headers)",
    )
    p.add_argument(
        "--margin-bottom",
        type=float,
        default=0.0,
        help="Skip text within bottom N points (footers)",
    )
    p.add_argument(
        "--no-cover", action="store_true", help="Do not embed page 1 as MP3 cover art"
    )
    add_common_args(p, "PDF")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.pages_per_chapter is not None and args.pages_per_chapter < 1:
        print("Error: --pages-per-chapter must be >= 1", file=sys.stderr)
        return 1

    if args.toc_level is not None and args.toc_level < 1:
        print("Error: --toc-level must be >= 1", file=sys.stderr)
        return 1

    return run_conversion(
        parser=parser,
        args=args,
        source_arg="pdf",
        source_label="PDF",
        tmp_prefix="pdf2audio_",
        parse_book=lambda path, parsed_args: parse_pdf(
            pdf_path=path,
            toc_level=parsed_args.toc_level,
            pages_per_chapter=parsed_args.pages_per_chapter,
            page_spec=parsed_args.pages,
            margin_top=parsed_args.margin_top,
            margin_bottom=parsed_args.margin_bottom,
            include_cover=not parsed_args.no_cover,
            extract_visuals=not parsed_args.no_companion_pdf,
        ),
        empty_chapters_error=(
            "No readable text found in PDF (it may be a scanned image PDF without OCR)."
        ),
        show_pages=True,
    )


if __name__ == "__main__":
    raise SystemExit(main())
