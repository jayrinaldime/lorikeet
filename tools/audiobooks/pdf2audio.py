#!/usr/bin/env python3
"""Convert a PDF book or document into per-chapter MP3 audiobook files using local Kokoro-82M."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pymupdf
import soundfile as sf
from tqdm import tqdm

from companion_pdf import VisualItem, build_companion_pdf

_ROOT_SRC = Path(__file__).resolve().parents[2] / "src"
if _ROOT_SRC.is_dir() and str(_ROOT_SRC) not in sys.path:
    sys.path.insert(0, str(_ROOT_SRC))
try:
    from kokoro_voice.models.pronunciations import (
        apply_pronunciations,
        find_book_pronunciations,
        load_dictionary,
    )
except ImportError:
    from pronunciations import (
        apply_pronunciations,
        find_book_pronunciations,
        load_dictionary,
    )

SAMPLE_RATE = 24000
AVG_WORDS_PER_MIN = 155
DEFAULT_PAGES_PER_CHAPTER = 20

VOICES: dict[str, list[str]] = {
    "American English (female)": [
        "af_heart",
        "af_alloy",
        "af_aoede",
        "af_bella",
        "af_jessica",
        "af_kore",
        "af_nicole",
        "af_nova",
        "af_river",
        "af_sarah",
        "af_sky",
    ],
    "American English (male)": [
        "am_adam",
        "am_echo",
        "am_eric",
        "am_fenrir",
        "am_liam",
        "am_michael",
        "am_onyx",
        "am_puck",
        "am_santa",
    ],
    "British English (female)": ["bf_alice", "bf_emma", "bf_isabella", "bf_lily"],
    "British English (male)": ["bm_daniel", "bm_fable", "bm_george", "bm_lewis"],
}
ALL_VOICES = [v for vs in VOICES.values() for v in vs]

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


@dataclass
class Chapter:
    index: int
    title: str
    paragraphs: list[str]
    start_page: int  # 1-indexed inclusive
    end_page: int  # 1-indexed inclusive
    visuals: list[VisualItem] = field(default_factory=list)

    @property
    def word_count(self) -> int:
        return sum(len(p.split()) for p in self.paragraphs)

    @property
    def page_label(self) -> str:
        if self.start_page == self.end_page:
            return f"p.{self.start_page}"
        return f"pp.{self.start_page}-{self.end_page}"


@dataclass
class BookData:
    title: str
    author: str
    total_pages: int
    chapters: list[Chapter]
    cover_bytes: bytes | None = None
    cover_ext: str = ".jpg"

    @property
    def all_visuals(self) -> list[VisualItem]:
        return [v for ch in self.chapters for v in ch.visuals]


# ---------- PDF parsing & text cleanup ----------


def _clean_text(text: str) -> str:
    """Normalize PDF artifacts, whitespace, and punctuation for natural TTS."""
    text = text.translate(_LIGATURES)
    text = text.replace("\xad", "")  # soft hyphen
    text = text.replace("\u200b", "")  # zero-width space
    # Normalize various Unicode spaces (NBSP, thin space, en/em space, etc.)
    text = re.sub(r"[\xa0\u2000-\u200a\u202f\u205f\u3000]", " ", text)
    # De-hyphenate words split across line breaks
    text = re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", text)
    # Join remaining line wraps inside a paragraph block
    text = text.replace("\n", " ")
    text = text.replace("…", "...")
    text = re.sub(r"\s*[—–]\s*", ", ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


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


def parse_selection(
    spec: str, total: int, unit_name: str = "Chapter"
) -> list[tuple[int, int]]:
    """Parse a 1-indexed range spec like '1-3,5,8-' into ordered (start, end) tuples."""
    ranges: list[tuple[int, int]] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start = int(start_s) if start_s.strip() else 1
            end = int(end_s) if end_s.strip() else total
            if start < 1 or end > total or start > end:
                raise ValueError(
                    f"Invalid {unit_name.lower()} range '{part}' (valid: 1-{total})"
                )
            ranges.append((start, end))
        else:
            idx = int(part)
            if idx < 1 or idx > total:
                raise ValueError(f"{unit_name} {idx} out of range (valid: 1-{total})")
            ranges.append((idx, idx))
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


# ---------- Text chunking ----------


def split_into_chunks(text: str, max_len: int = 350) -> list[str]:
    """Split a paragraph into sentence-sized chunks safe for Kokoro's token limit."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks: list[str] = []
    buf = ""

    def flush():
        nonlocal buf
        if buf:
            chunks.append(buf)
            buf = ""

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(sent) > max_len:
            flush()
            while len(sent) > max_len:
                cut = max(sent.rfind(", ", 0, max_len), sent.rfind("; ", 0, max_len))
                if cut < max_len // 3:
                    cut = sent.rfind(" ", 0, max_len)
                if cut <= 0:
                    cut = max_len
                else:
                    cut += 1
                chunks.append(sent[:cut].strip())
                sent = sent[cut:].strip()
            if sent:
                buf = sent
        elif len(buf) + len(sent) + 1 <= max_len:
            buf = f"{buf} {sent}".strip()
        else:
            flush()
            buf = sent

    flush()
    return chunks


# ---------- Audio generation & MP3 encoding ----------


def sanitize_filename(name: str, max_len: int = 80) -> str:
    """Make a string safe for filenames across macOS/Linux/Windows."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" .")
    return cleaned or "Untitled"


def encode_mp3(
    wav_path: Path,
    mp3_path: Path,
    bitrate: str,
    title: str,
    album: str,
    artist: str,
    track_num: int,
    total_tracks: int,
    cover_path: Path | None = None,
) -> None:
    """Encode WAV to MP3 with ID3v2 metadata and optional cover art using ffmpeg."""
    tmp_mp3 = mp3_path.with_suffix(".tmp.mp3")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_path)]

    if cover_path is not None and cover_path.exists():
        cmd += [
            "-i",
            str(cover_path),
            "-map",
            "0:a",
            "-map",
            "1:v",
            "-c:v",
            "copy",
            "-metadata:s:v",
            "title=Album cover",
            "-metadata:s:v",
            "comment=Cover (front)",
        ]

    cmd += [
        "-c:a",
        "libmp3lame",
        "-b:a",
        bitrate,
        "-ar",
        str(SAMPLE_RATE),
        "-id3v2_version",
        "3",
        "-metadata",
        f"title={title}",
        "-metadata",
        f"album={album}",
        "-metadata",
        f"artist={artist}",
        "-metadata",
        f"track={track_num}/{total_tracks}",
        str(tmp_mp3),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        tmp_mp3.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg failed: {result.stderr.strip()}")
    tmp_mp3.replace(mp3_path)


WAV_FLUSH_SAMPLES = (
    10 * 1024 * 1024
) // 4  # ~10 MB float32 buffer before flushing to disk


def synthesize_chapter_to_wav(
    pipeline,
    chapter: Chapter,
    wav_path: Path,
    voice: str,
    speed: float,
    pause_seconds: float,
    announce_title: bool,
    flush_samples: int = WAV_FLUSH_SAMPLES,
) -> float:
    """Synthesize all paragraphs of a chapter to a WAV file with ~10 MB RAM buffering."""
    import soundfile as sf

    paragraphs = list(chapter.paragraphs)
    if announce_title and paragraphs:
        first_norm = paragraphs[0].lower().strip(" .:;-")
        title_norm = chapter.title.lower().strip(" .:;-")
        if not first_norm.startswith(title_norm):
            paragraphs.insert(0, chapter.title)

    work_items: list[tuple[str, bool]] = []
    for para in paragraphs:
        chunks = split_into_chunks(para)
        for i, chunk in enumerate(chunks):
            work_items.append((chunk, i == len(chunks) - 1))

    silence = (
        np.zeros(int(SAMPLE_RATE * pause_seconds), dtype=np.float32)
        if pause_seconds > 0
        else None
    )
    buffer: list[np.ndarray] = []
    buffered_samples = 0
    total_samples = 0

    pbar = tqdm(
        work_items,
        desc=f"Ch {chapter.index:02d}",
        unit="chunk",
        leave=False,
    )
    with sf.SoundFile(
        str(wav_path), mode="w", samplerate=SAMPLE_RATE, channels=1, subtype="PCM_16"
    ) as wav_file:

        def flush() -> None:
            nonlocal buffered_samples
            if not buffer:
                return
            wav_file.write(np.concatenate(buffer))
            buffer.clear()
            buffered_samples = 0

        for chunk_text, is_para_end in pbar:
            for _, _, audio in pipeline(
                chunk_text, voice=voice, speed=speed, split_pattern=r"\n+"
            ):
                if audio is not None and len(audio) > 0:
                    arr = np.asarray(audio, dtype=np.float32)
                    buffer.append(arr)
                    buffered_samples += len(arr)
                    total_samples += len(arr)
            if is_para_end and silence is not None and total_samples > 0:
                buffer.append(silence)
                buffered_samples += len(silence)
                total_samples += len(silence)
            if buffered_samples >= flush_samples:
                flush()

        flush()
        if total_samples == 0:
            wav_file.write(np.zeros(SAMPLE_RATE, dtype=np.float32))
            total_samples = SAMPLE_RATE

    return total_samples / SAMPLE_RATE


# ---------- CLI helpers ----------


def format_duration(seconds: float) -> str:
    mins, secs = divmod(int(round(seconds)), 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}h {mins:02d}m {secs:02d}s"
    return f"{mins}m {secs:02d}s"


def print_voices() -> None:
    print("Available Kokoro voices:")
    for group, voices in VOICES.items():
        print(f"  {group}:")
        print(f"    {', '.join(voices)}")


def print_chapters(book: BookData) -> None:
    print(f"Title:    {book.title}")
    print(f"Author:   {book.author}")
    print(f"Pages:    {book.total_pages}")
    print(f"Chapters: {len(book.chapters)}")
    print()
    total_words = 0
    for ch in book.chapters:
        total_words += ch.word_count
        est_sec = (ch.word_count / AVG_WORDS_PER_MIN) * 60
        title_col = ch.title if len(ch.title) <= 48 else ch.title[:45] + "..."
        print(
            f"  {ch.index:3d}. {title_col:<48} {ch.page_label:<12} "
            f"{ch.word_count:6d} words  (~{format_duration(est_sec)})"
        )
    est_total = (total_words / AVG_WORDS_PER_MIN) * 60
    print()
    print(f"Total: {total_words:,} words (~{format_duration(est_total)} at 1.0x speed)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pdf2audio",
        description="Convert a PDF into per-chapter MP3 audiobook files using Kokoro-82M.",
    )
    p.add_argument("pdf", nargs="?", type=Path, help="Path to the .pdf file")
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output directory (default: <book>_audiobook next to the PDF)",
    )
    p.add_argument(
        "-v",
        "--voice",
        default="af_heart",
        help="Kokoro voice name (default: af_heart)",
    )
    p.add_argument(
        "-s",
        "--speed",
        type=float,
        default=1.0,
        help="Speech speed multiplier (default: 1.0)",
    )
    p.add_argument(
        "-c", "--chapters", help="Chapters to convert, e.g. '1-3,5' or '2-' (1-indexed)"
    )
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
    p.add_argument(
        "--bitrate",
        default="128k",
        help="MP3 bitrate, e.g. 64k, 128k, 192k (default: 128k)",
    )
    p.add_argument(
        "--pause",
        type=float,
        default=0.5,
        help="Pause between paragraphs in seconds (default: 0.5)",
    )
    p.add_argument(
        "--announce-title",
        action="store_true",
        help="Read chapter title aloud if not already at start",
    )
    p.add_argument(
        "--no-companion-pdf",
        action="store_true",
        help="Do not generate a companion Visuals PDF for figures/tables",
    )
    p.add_argument(
        "--no-pronunciations",
        action="store_true",
        help="Skip custom pronunciation dictionary and normalization rules",
    )
    p.add_argument(
        "--pronunciations",
        type=Path,
        help="Path to a custom pronunciations YAML file to use instead of the default",
    )
    p.add_argument(
        "--overwrite",
        action="store_true",
        help="Re-generate existing MP3 files instead of skipping",
    )
    p.add_argument(
        "--list-chapters", action="store_true", help="List detected chapters and exit"
    )
    p.add_argument(
        "--list-voices", action="store_true", help="List available voices and exit"
    )
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_voices:
        print_voices()
        return 0

    if not args.pdf:
        parser.error("the following arguments are required: pdf")

    if args.pages_per_chapter is not None and args.pages_per_chapter < 1:
        print("Error: --pages-per-chapter must be >= 1", file=sys.stderr)
        return 1

    if args.toc_level is not None and args.toc_level < 1:
        print("Error: --toc-level must be >= 1", file=sys.stderr)
        return 1

    pdf_path: Path = args.pdf.expanduser().resolve()
    if not pdf_path.is_file():
        print(f"Error: PDF file not found: {pdf_path}", file=sys.stderr)
        return 1

    try:
        book = parse_pdf(
            pdf_path=pdf_path,
            toc_level=args.toc_level,
            pages_per_chapter=args.pages_per_chapter,
            page_spec=args.pages,
            margin_top=args.margin_top,
            margin_bottom=args.margin_bottom,
            include_cover=not args.no_cover,
            extract_visuals=not args.no_companion_pdf,
        )
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    if not book.chapters:
        print(
            "Error: No readable text found in PDF (it may be a scanned image PDF without OCR).",
            file=sys.stderr,
        )
        return 1

    if args.list_chapters:
        print_chapters(book)
        return 0

    if shutil.which("ffmpeg") is None:
        print(
            "Error: ffmpeg is required for MP3 encoding. Install it with: brew install ffmpeg",
            file=sys.stderr,
        )
        return 1

    if not (0.5 <= args.speed <= 2.5):
        print("Error: --speed must be between 0.5 and 2.5", file=sys.stderr)
        return 1

    if args.chapters:
        try:
            selected_ranges = parse_selection(
                args.chapters, len(book.chapters), unit_name="Chapter"
            )
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        selected = {i for start, end in selected_ranges for i in range(start, end + 1)}
        chapters_to_run = [ch for ch in book.chapters if ch.index in selected]
    else:
        chapters_to_run = book.chapters

    out_dir: Path = (
        (args.output or pdf_path.parent / f"{pdf_path.stem}_audiobook")
        .expanduser()
        .resolve()
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    if not args.no_companion_pdf and book.all_visuals:
        visuals_pdf_path = out_dir / f"{sanitize_filename(book.title)} - Visuals.pdf"
        replacements = build_companion_pdf(
            book_title=book.title,
            author=book.author,
            visuals=book.all_visuals,
            output_pdf_path=visuals_pdf_path,
        )
        for ch in book.chapters:
            ch.paragraphs = [replacements.get(p, p) for p in ch.paragraphs]
        print(
            f"Visuals:  {len(book.all_visuals)} figure(s)/table(s) saved to {visuals_pdf_path.name}"
        )

    if not args.no_pronunciations:
        if args.pronunciations is not None:
            dict_path = args.pronunciations.expanduser().resolve()
            entries, rules = load_dictionary(global_path=dict_path, override_path=None)
            print(f"Dict:     {dict_path}")
        else:
            override_path = find_book_pronunciations(pdf_path)
            entries, rules = load_dictionary(override_path=override_path)
            if override_path is not None:
                print(f"Dict:     default + {override_path.name}")
        for ch in book.chapters:
            ch.paragraphs = [
                p
                if p.startswith("__VISUAL_MARKER_")
                else apply_pronunciations(p, entries=entries, rules=rules)
                for p in ch.paragraphs
            ]

    pad = max(2, len(str(len(book.chapters))))

    def chapter_mp3_path(ch: Chapter) -> Path:
        return out_dir / f"{ch.index:0{pad}d} - {sanitize_filename(ch.title)}.mp3"

    print(f"Book:     {book.title} — {book.author}")
    print(f"Voice:    {args.voice} (speed {args.speed}x)")
    print(
        f"Chapters: {len(chapters_to_run)} of {len(book.chapters)} ({book.total_pages} pages)"
    )
    print(f"Output:   {out_dir}")
    print()

    pending = [
        ch
        for ch in chapters_to_run
        if args.overwrite
        or not (
            chapter_mp3_path(ch).exists() and chapter_mp3_path(ch).stat().st_size > 0
        )
    ]
    if not pending:
        print("All selected chapters already exist. Pass --overwrite to re-generate.")
        return 0

    # Load Kokoro lazily so --list-chapters, --list-voices, and already-done runs stay instant
    t0 = time.monotonic()
    print("Loading Kokoro-82M model...", flush=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from kokoro import KPipeline

        lang_code = args.voice[0]
        pipeline = KPipeline(lang_code=lang_code, repo_id="hexgrad/Kokoro-82M")
    print(f"Model ready ({time.monotonic() - t0:.1f}s)\n", flush=True)

    with tempfile.TemporaryDirectory(prefix="pdf2audio_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        cover_path: Path | None = None
        if book.cover_bytes:
            cover_path = tmp_dir / f"cover{book.cover_ext}"
            cover_path.write_bytes(book.cover_bytes)

        total_audio_sec = 0.0
        t_start = time.monotonic()

        for ch in chapters_to_run:
            mp3_path = chapter_mp3_path(ch)
            filename = mp3_path.name

            if mp3_path.exists() and mp3_path.stat().st_size > 0 and not args.overwrite:
                print(
                    f"[{ch.index:0{pad}d}/{len(book.chapters)}] Skipping (exists): {filename}"
                )
                continue

            ch_t0 = time.monotonic()
            wav_path = tmp_dir / f"ch_{ch.index:0{pad}d}.wav"
            audio_sec = synthesize_chapter_to_wav(
                pipeline=pipeline,
                chapter=ch,
                wav_path=wav_path,
                voice=args.voice,
                speed=args.speed,
                pause_seconds=args.pause,
                announce_title=args.announce_title,
            )

            encode_mp3(
                wav_path=wav_path,
                mp3_path=mp3_path,
                bitrate=args.bitrate,
                title=ch.title,
                album=book.title,
                artist=book.author,
                track_num=ch.index,
                total_tracks=len(book.chapters),
                cover_path=cover_path,
            )
            wav_path.unlink(missing_ok=True)

            total_audio_sec += audio_sec
            elapsed = time.monotonic() - ch_t0
            size_mb = mp3_path.stat().st_size / (1024 * 1024)
            print(
                f"[{ch.index:0{pad}d}/{len(book.chapters)}] {filename} "
                f"({format_duration(audio_sec)}, {size_mb:.1f} MB, generated in {elapsed:.1f}s)"
            )

    total_elapsed = time.monotonic() - t_start
    print()
    print(
        f"Done! Generated {format_duration(total_audio_sec)} of audio in {format_duration(total_elapsed)}."
    )
    print(f"Saved to: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
