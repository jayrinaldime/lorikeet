"""Shared CLI argument definitions, selection parsing, and listing helpers."""

from __future__ import annotations

import argparse
from pathlib import Path

from .models import AVG_WORDS_PER_MIN, VOICES, BookData
from .text import format_duration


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


def parse_chapter_selection(spec: str, total: int) -> set[int]:
    """Parse a chapter selection string like '1-3,5,8-' into 1-based indices."""
    ranges = parse_selection(spec, total, unit_name="Chapter")
    return {i for start, end in ranges for i in range(start, end + 1)}


def print_voices() -> None:
    print("Available Kokoro voices:")
    for group, voices in VOICES.items():
        print(f"  {group}:")
        print(f"    {', '.join(voices)}")


def print_chapters(book: BookData, show_pages: bool = False) -> None:
    print(f"Title:    {book.title}")
    print(f"Author:   {book.author}")
    if show_pages and book.total_pages:
        print(f"Pages:    {book.total_pages}")
    print(f"Chapters: {len(book.chapters)}")
    print()
    total_words = 0
    for ch in book.chapters:
        total_words += ch.word_count
        est_sec = (ch.word_count / AVG_WORDS_PER_MIN) * 60
        if show_pages:
            title_col = ch.title if len(ch.title) <= 48 else ch.title[:45] + "..."
            print(
                f"  {ch.index:3d}. {title_col:<48} {ch.page_label:<12} "
                f"{ch.word_count:6d} words  (~{format_duration(est_sec)})"
            )
        else:
            print(
                f"  {ch.index:3d}. {ch.title:<55} "
                f"{ch.word_count:6d} words  (~{format_duration(est_sec)})"
            )
    est_total = (total_words / AVG_WORDS_PER_MIN) * 60
    print()
    print(f"Total: {total_words:,} words (~{format_duration(est_total)} at 1.0x speed)")


def add_common_args(parser: argparse.ArgumentParser, source_label: str) -> None:
    """Register CLI flags shared between EPUB and PDF audiobook converters."""
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help=f"Output directory (default: <book>_audiobook next to the {source_label})",
    )
    parser.add_argument(
        "-v",
        "--voice",
        default="af_heart",
        help="Kokoro voice name (default: af_heart)",
    )
    parser.add_argument(
        "-s",
        "--speed",
        type=float,
        default=1.0,
        help="Speech speed multiplier (default: 1.0)",
    )
    parser.add_argument(
        "-c",
        "--chapters",
        help="Chapters to convert, e.g. '1-3,5' or '2-' (1-indexed)",
    )
    parser.add_argument(
        "--bitrate",
        default="128k",
        help="MP3 bitrate, e.g. 64k, 128k, 192k (default: 128k)",
    )
    parser.add_argument(
        "--pause",
        type=float,
        default=0.5,
        help="Pause between paragraphs in seconds (default: 0.5)",
    )
    parser.add_argument(
        "--announce-title",
        action="store_true",
        help="Read chapter title aloud if not already at start",
    )
    parser.add_argument(
        "--no-companion-pdf",
        action="store_true",
        help="Do not generate a companion Visuals PDF for figures/tables",
    )
    parser.add_argument(
        "--no-pronunciations",
        action="store_true",
        help="Skip custom pronunciation dictionary and normalization rules",
    )
    parser.add_argument(
        "--pronunciations",
        type=Path,
        help="Path to a custom pronunciations YAML file to use instead of the default",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Re-generate existing MP3 files instead of skipping",
    )
    parser.add_argument(
        "--list-chapters",
        action="store_true",
        help="List detected chapters and exit",
    )
    parser.add_argument(
        "--list-voices",
        action="store_true",
        help="List available voices and exit",
    )
