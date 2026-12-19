#!/usr/bin/env python3
"""Batch-convert a folder of EPUB and PDF files into MP3 audiobooks."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent


def find_books(input_dir: Path) -> list[Path]:
    books = [
        p for p in sorted(input_dir.rglob("*"))
        if p.is_file() and p.suffix.lower() in {".epub", ".pdf"} and not p.name.startswith(".")
    ]
    return books


def format_duration(seconds: float) -> str:
    mins, secs = divmod(int(round(seconds)), 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}h {mins:02d}m {secs:02d}s"
    return f"{mins}m {secs:02d}s"


def build_book_command(book: Path, book_out: Path, args: argparse.Namespace) -> list[str]:
    """Build the epub2audio.py or pdf2audio.py command for a single book."""
    script = SCRIPT_DIR / ("epub2audio.py" if book.suffix.lower() == ".epub" else "pdf2audio.py")
    cmd = [
        sys.executable,
        str(script),
        str(book),
        "-o", str(book_out),
        "-v", args.voice,
        "-s", str(args.speed),
        "--bitrate", args.bitrate,
        "--pause", str(args.pause),
    ]
    if args.announce_title:
        cmd.append("--announce-title")
    if args.overwrite:
        cmd.append("--overwrite")
    return cmd


def convert_one_book(
    idx: int,
    total: int,
    book: Path,
    output_root: Path,
    args: argparse.Namespace,
    print_lock: threading.Lock | None = None,
) -> tuple[str, int]:
    """Convert one book via subprocess and optionally delete source on verified success."""
    book_out = output_root / book.stem
    cmd = build_book_command(book, book_out, args)
    tag = f"[{book.name}]"

    def log(msg: str, *, err: bool = False) -> None:
        stream = sys.stderr if err else sys.stdout
        if print_lock is not None:
            with print_lock:
                print(msg, file=stream, flush=True)
        else:
            print(msg, file=stream, flush=True)

    log(f"\n========== [{idx}/{total}] {book.name} ==========")
    t0 = time.monotonic()

    if args.workers == 1:
        res_code = subprocess.run(cmd).returncode
    else:
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
        )
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.rstrip("\r\n")
            if line:
                log(f"{tag} {line}")
        res_code = proc.wait()

    elapsed = format_duration(time.monotonic() - t0)
    if res_code == 0:
        log(f"Finished {book.name} in {elapsed}")
        if args.delete_source:
            has_mp3 = any(p.stat().st_size > 0 for p in book_out.glob("*.mp3"))
            if has_mp3:
                book.unlink()
                log(f"Deleted source file: {book}")
            else:
                log(f"Warning: skipping delete for {book.name} (no non-empty MP3 found in {book_out})", err=True)
    else:
        log(f"FAILED {book.name} (exit {res_code}) after {elapsed}", err=True)

    return book.name, res_code


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="batch_convert",
        description="Batch-convert all .epub and .pdf files in a directory to MP3 audiobooks.",
    )
    p.add_argument("input_dir", type=Path, help="Folder containing .epub and/or .pdf files (searched recursively)")
    p.add_argument("-o", "--output", type=Path, required=True, help="Root output directory for audiobook folders")
    p.add_argument("-v", "--voice", default="af_heart", help="Kokoro voice name (default: af_heart)")
    p.add_argument("-s", "--speed", type=float, default=1.0, help="Speech speed multiplier (default: 1.0)")
    p.add_argument("--bitrate", default="128k", help="MP3 bitrate (default: 128k)")
    p.add_argument("--pause", type=float, default=0.5, help="Pause between paragraphs in seconds (default: 0.5)")
    p.add_argument("-w", "--workers", type=int, default=1, help="Parallel book worker processes (default: 1; try 2 on Colab T4)")
    p.add_argument("--announce-title", action="store_true", help="Read chapter titles aloud")
    p.add_argument("--overwrite", action="store_true", help="Re-generate existing MP3 files")
    p.add_argument("--delete-source", action="store_true", help="Delete each source file after its conversion succeeds")
    p.add_argument("--dry-run", action="store_true", help="List books that would be converted and exit")
    args = p.parse_args(argv)

    if args.workers < 1:
        p.error("--workers must be >= 1")

    input_dir = args.input_dir.expanduser().resolve()
    if not input_dir.is_dir():
        print(f"Error: Input directory not found: {input_dir}", file=sys.stderr)
        return 1

    output_root = args.output.expanduser().resolve()
    books = find_books(input_dir)
    if not books:
        print(f"No .epub or .pdf files found in {input_dir}")
        return 0

    print(f"Found {len(books)} book(s) in {input_dir} (workers={args.workers}):")
    for idx, book in enumerate(books, 1):
        rel = book.relative_to(input_dir)
        print(f"  {idx:2d}. {rel}")

    if args.dry_run:
        return 0

    output_root.mkdir(parents=True, exist_ok=True)
    succeeded: list[str] = []
    failed: list[tuple[str, int]] = []
    t_all = time.monotonic()

    if args.workers == 1 or len(books) == 1:
        for idx, book in enumerate(books, 1):
            name, code = convert_one_book(idx, len(books), book, output_root, args)
            if code == 0:
                succeeded.append(name)
            else:
                failed.append((name, code))
    else:
        print_lock = threading.Lock()
        max_workers = min(args.workers, len(books))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [
                pool.submit(convert_one_book, idx, len(books), book, output_root, args, print_lock)
                for idx, book in enumerate(books, 1)
            ]
            for fut in as_completed(futures):
                name, code = fut.result()
                if code == 0:
                    succeeded.append(name)
                else:
                    failed.append((name, code))

    print()
    print(f"Batch complete in {format_duration(time.monotonic() - t_all)}: {len(succeeded)} succeeded, {len(failed)} failed.")
    if failed:
        print("Failed books:", file=sys.stderr)
        for name, code in failed:
            print(f"  - {name} (exit {code})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
