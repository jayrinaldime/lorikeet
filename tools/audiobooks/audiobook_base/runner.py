"""End-to-end conversion workflow shared by EPUB and PDF audiobook CLIs."""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
import warnings
from collections.abc import Callable
from pathlib import Path

from companion_pdf import build_companion_pdf

from .audio import encode_mp3, synthesize_chapter_to_wav
from .cli import parse_chapter_selection, print_chapters, print_voices
from .models import BookData, Chapter
from .text import format_duration, sanitize_filename

_ROOT_SRC = Path(__file__).resolve().parents[3] / "src"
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


def run_conversion(
    *,
    parser: argparse.ArgumentParser,
    args: argparse.Namespace,
    source_arg: str,
    source_label: str,
    tmp_prefix: str,
    parse_book: Callable[[Path, argparse.Namespace], BookData],
    empty_chapters_error: str,
    show_pages: bool = False,
) -> int:
    """Shared end-to-end CLI execution flow for EPUB and PDF audiobook converters."""
    if args.list_voices:
        print_voices()
        return 0

    raw_source: Path | None = getattr(args, source_arg)
    if not raw_source:
        parser.error(f"the following arguments are required: {source_arg}")

    source_path: Path = raw_source.expanduser().resolve()
    if not source_path.is_file():
        print(f"Error: {source_label} file not found: {source_path}", file=sys.stderr)
        return 1

    try:
        book = parse_book(source_path, args)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    if not book.chapters:
        print(f"Error: {empty_chapters_error}", file=sys.stderr)
        return 1

    if args.list_chapters:
        print_chapters(book, show_pages=show_pages)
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
            selected = parse_chapter_selection(args.chapters, len(book.chapters))
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        chapters_to_run = [ch for ch in book.chapters if ch.index in selected]
    else:
        chapters_to_run = book.chapters

    out_dir: Path = (
        (args.output or source_path.parent / f"{source_path.stem}_audiobook")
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
            override_path = find_book_pronunciations(source_path)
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

    pages_suffix = (
        f" ({book.total_pages} pages)" if show_pages and book.total_pages else ""
    )
    print(f"Book:     {book.title} — {book.author}")
    print(f"Voice:    {args.voice} (speed {args.speed}x)")
    print(f"Chapters: {len(chapters_to_run)} of {len(book.chapters)}{pages_suffix}")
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

    with tempfile.TemporaryDirectory(prefix=tmp_prefix) as tmp_dir_str:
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
