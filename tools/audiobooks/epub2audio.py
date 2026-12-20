#!/usr/bin/env python3
"""Convert an EPUB book into per-chapter MP3 audiobook files using local Kokoro-82M."""

from __future__ import annotations

import argparse
import posixpath
import warnings
from pathlib import Path
from urllib.parse import unquote

import ebooklib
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
    parse_chapter_selection,
    print_chapters,
    print_voices,
    run_conversion,
    sanitize_filename,
    split_into_chunks,
    synthesize_chapter_to_wav,
)
from bs4 import BeautifulSoup, Tag, XMLParsedAsHTMLWarning
from companion_pdf import VisualItem
from ebooklib import epub

__all__ = [
    "ALL_VOICES",
    "AVG_WORDS_PER_MIN",
    "SAMPLE_RATE",
    "VOICES",
    "WAV_FLUSH_SAMPLES",
    "BookData",
    "Chapter",
    "build_parser",
    "encode_mp3",
    "format_duration",
    "main",
    "parse_chapter_selection",
    "parse_epub",
    "print_chapters",
    "print_voices",
    "sanitize_filename",
    "split_into_chunks",
    "synthesize_chapter_to_wav",
]


# ---------- EPUB parsing ----------


def _clean_text(text: str) -> str:
    """Normalize whitespace and punctuation for natural TTS pronunciation."""
    return normalize_tts_text(text.replace("\xa0", " "))


def _flatten_toc(toc_items) -> dict[str, str]:
    """Map normalized href (without fragment) -> TOC title."""
    mapping: dict[str, str] = {}

    def walk(items):
        for item in items:
            if isinstance(item, epub.Link):
                href = unquote(item.href.split("#", 1)[0])
                title = _clean_text(item.title or "")
                if href and title and href not in mapping:
                    mapping[href] = title
            elif isinstance(item, tuple) and len(item) == 2:
                section, children = item
                if isinstance(section, epub.Section) and getattr(section, "href", None):
                    href = unquote(section.href.split("#", 1)[0])
                    title = _clean_text(section.title or "")
                    if href and title and href not in mapping:
                        mapping[href] = title
                walk(children)

    walk(toc_items)
    return mapping


def _extract_cover(book: epub.EpubBook) -> tuple[bytes | None, str]:
    """Attempt to extract cover image bytes and file extension from the EPUB."""
    # 1. Explicit cover item
    for item in book.get_items_of_type(ebooklib.ITEM_COVER):
        ext = Path(item.get_name()).suffix.lower() or ".jpg"
        return item.get_content(), ext

    # 2. Metadata cover reference
    cover_id = None
    for _, meta in book.get_metadata("OPF", "cover"):
        if isinstance(meta, dict) and meta.get("content"):
            cover_id = meta["content"]
            break
    if cover_id:
        item = book.get_item_with_id(cover_id)
        if item is not None:
            ext = Path(item.get_name()).suffix.lower() or ".jpg"
            return item.get_content(), ext

    # 3. Image item with "cover" in its name or id
    for item in book.get_items_of_type(ebooklib.ITEM_IMAGE):
        name = (item.get_name() or "").lower()
        item_id = (item.get_id() or "").lower()
        if "cover" in name or "cover" in item_id:
            ext = Path(name).suffix.lower() or ".jpg"
            return item.get_content(), ext

    return None, ".jpg"


def _resolve_epub_image(
    book: epub.EpubBook,
    doc_href: str,
    img_src: str,
) -> bytes | None:
    """Resolve an <img src=...> relative to the chapter href and return bytes if non-decorative."""
    if not img_src or img_src.startswith("data:"):
        return None
    clean_src = unquote(img_src.split("#", 1)[0].split("?", 1)[0])
    doc_dir = posixpath.dirname(doc_href)
    candidate = (
        posixpath.normpath(posixpath.join(doc_dir, clean_src))
        if doc_dir
        else posixpath.normpath(clean_src)
    )

    item = book.get_item_with_href(candidate)
    if item is None:
        item = book.get_item_with_href(clean_src.lstrip("./"))
    if item is None:
        target_name = posixpath.basename(clean_src)
        for img_item in book.get_items_of_type(ebooklib.ITEM_IMAGE):
            if posixpath.basename(img_item.get_name() or "") == target_name:
                item = img_item
                break
    if item is None:
        return None

    data = item.get_content()
    if not data or len(data) < 2048:
        return None
    try:
        pix = pymupdf.Pixmap(data)
        if pix.width < 80 or pix.height < 80:
            return None
    except Exception:
        return None
    return data


def _extract_paragraphs_and_visuals(
    soup: BeautifulSoup,
    book: epub.EpubBook,
    doc_href: str,
    chapter_index: int,
    chapter_title: str,
    extract_visuals: bool = True,
) -> tuple[list[str], list[VisualItem]]:
    """Extract readable paragraphs plus figures/tables in reading order."""
    body = soup.body or soup
    for tag in body.find_all(["script", "style", "noscript", "nav", "head"]):
        tag.decompose()

    paragraphs: list[str] = []
    visuals: list[VisualItem] = []
    fig_counter = 0
    tbl_counter = 0
    seen_imgs: set[str] = set()

    if not extract_visuals:
        block_tags = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote"}
        for el in body.find_all(block_tags):
            if isinstance(el, Tag) and el.find(block_tags) is not None:
                continue
            text = _clean_text(el.get_text(" ", strip=True))
            if text:
                paragraphs.append(text)
        return paragraphs, visuals

    block_tags = {
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "p",
        "li",
        "blockquote",
        "table",
        "img",
        "figcaption",
    }

    for el in body.find_all(block_tags):
        if not isinstance(el, Tag):
            continue
        # Skip elements nested inside a table (the whole table is handled as a VisualItem)
        if el.name != "table" and el.find_parent("table") is not None:
            continue

        if el.name == "table":
            if el.find_parent("table") is not None:
                continue
            rows = el.find_all("tr")
            cells = el.find_all(["td", "th"])
            if len(rows) < 2 or len(cells) < 2:
                continue
            tbl_counter += 1
            caption_tag = el.find("caption")
            cap_text = (
                _clean_text(caption_tag.get_text(" ", strip=True))
                if caption_tag
                else ""
            )
            v = VisualItem(
                uid=f"ch{chapter_index}_tbl{tbl_counter}",
                chapter_index=chapter_index,
                chapter_title=chapter_title,
                kind="Table",
                label=f"Table {tbl_counter}",
                caption=cap_text,
                table_html=str(el),
            )
            visuals.append(v)
            paragraphs.append(v.marker_token)
            continue

        if el.name == "img":
            src = el.get("src") or ""
            if not src or src in seen_imgs:
                continue
            img_bytes = _resolve_epub_image(book, doc_href, src)
            if img_bytes is None:
                continue
            seen_imgs.add(src)
            fig_counter += 1
            cap_text = ""
            fig_parent = el.find_parent("figure")
            if fig_parent:
                fc = fig_parent.find("figcaption")
                if fc:
                    cap_text = _clean_text(fc.get_text(" ", strip=True))
            if not cap_text:
                cap_text = _clean_text(el.get("alt") or "")
            v = VisualItem(
                uid=f"ch{chapter_index}_fig{fig_counter}",
                chapter_index=chapter_index,
                chapter_title=chapter_title,
                kind="Figure",
                label=f"Figure {fig_counter}",
                caption=cap_text,
                image_bytes=img_bytes,
            )
            visuals.append(v)
            paragraphs.append(v.marker_token)
            continue

        # Text blocks: avoid duplicating nested blocks like <blockquote><p>...</p></blockquote>
        text_blocks = {
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "p",
            "li",
            "blockquote",
            "figcaption",
        }
        if el.find(text_blocks) is not None:
            continue
        text = _clean_text(el.get_text(" ", strip=True))
        if text:
            paragraphs.append(text)

    if not paragraphs:
        raw = body.get_text("\n", strip=True)
        for line in raw.splitlines():
            text = _clean_text(line)
            if text:
                paragraphs.append(text)

    return paragraphs, visuals


def _guess_title(
    soup: BeautifulSoup, toc_map: dict[str, str], href: str, index: int
) -> str:
    """Pick the best human-readable title for a chapter."""
    norm_href = unquote(href)
    if norm_href in toc_map:
        return toc_map[norm_href]
    basename = Path(norm_href).name
    for k, v in toc_map.items():
        if Path(k).name == basename:
            return v

    for tag_name in ("h1", "h2", "h3"):
        heading = soup.find(tag_name)
        if heading:
            t = _clean_text(heading.get_text(" ", strip=True))
            if t and len(t) <= 120:
                return t

    if soup.title and soup.title.string:
        t = _clean_text(soup.title.string)
        if t and t.lower() not in {"unknown", "untitled", "chapter"} and len(t) <= 120:
            return t

    return f"Chapter {index}"


def parse_epub(epub_path: Path, extract_visuals: bool = True) -> BookData:
    """Parse an EPUB file into metadata, cover art, and ordered chapters."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        book = epub.read_epub(str(epub_path))

    title_meta = book.get_metadata("DC", "title")
    title = (
        _clean_text(title_meta[0][0])
        if title_meta and title_meta[0][0]
        else epub_path.stem
    )

    creator_meta = book.get_metadata("DC", "creator")
    author = (
        _clean_text(creator_meta[0][0])
        if creator_meta and creator_meta[0][0]
        else "Unknown Author"
    )

    cover_bytes, cover_ext = _extract_cover(book)
    toc_map = _flatten_toc(book.toc)

    chapters: list[Chapter] = []
    seen_ids: set[str] = set()

    # Walk spine in reading order
    spine_items = []
    for item_id, _linear in book.spine:
        if item_id in seen_ids:
            continue
        seen_ids.add(item_id)
        item = book.get_item_with_id(item_id)
        if item is not None and item.get_type() == ebooklib.ITEM_DOCUMENT:
            spine_items.append(item)

    # Fallback if spine is empty
    if not spine_items:
        spine_items = list(book.get_items_of_type(ebooklib.ITEM_DOCUMENT))

    for item in spine_items:
        raw_html = item.get_content()
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
            soup = BeautifulSoup(raw_html, "lxml")

        idx = len(chapters) + 1
        ch_title = _guess_title(soup, toc_map, item.get_name(), idx)
        paragraphs, visuals = _extract_paragraphs_and_visuals(
            soup=soup,
            book=book,
            doc_href=item.get_name(),
            chapter_index=idx,
            chapter_title=ch_title,
            extract_visuals=extract_visuals,
        )
        if not paragraphs:
            continue

        # Skip tiny non-content pages (e.g., blank page or stray page number)
        word_count = sum(
            len(p.split()) for p in paragraphs if not p.startswith("__VISUAL_MARKER_")
        )
        if word_count < 3 and not visuals:
            continue

        chapters.append(
            Chapter(
                index=idx,
                title=ch_title,
                paragraphs=paragraphs,
                href=item.get_name(),
                visuals=visuals,
            )
        )

    return BookData(
        title=title,
        author=author,
        chapters=chapters,
        cover_bytes=cover_bytes,
        cover_ext=cover_ext,
    )


# ---------- CLI ----------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="epub2audio",
        description="Convert an EPUB book into per-chapter MP3 audiobook files using Kokoro-82M.",
    )
    p.add_argument("epub", nargs="?", type=Path, help="Path to the .epub file")
    add_common_args(p, "EPUB")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return run_conversion(
        parser=parser,
        args=args,
        source_arg="epub",
        source_label="EPUB",
        tmp_prefix="epub2audio_",
        parse_book=lambda path, parsed_args: parse_epub(
            path, extract_visuals=not parsed_args.no_companion_pdf
        ),
        empty_chapters_error="No readable chapters found in EPUB.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
