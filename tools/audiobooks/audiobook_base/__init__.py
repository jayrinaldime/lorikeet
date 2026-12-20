"""Shared package for EPUB and PDF audiobook converters."""

from .audio import WAV_FLUSH_SAMPLES, encode_mp3, synthesize_chapter_to_wav
from .cli import (
    add_common_args,
    parse_chapter_selection,
    parse_selection,
    print_chapters,
    print_voices,
)
from .models import (
    ALL_VOICES,
    AVG_WORDS_PER_MIN,
    SAMPLE_RATE,
    VOICES,
    BookData,
    Chapter,
)
from .runner import run_conversion
from .text import (
    format_duration,
    normalize_tts_text,
    sanitize_filename,
    split_into_chunks,
)

__all__ = [
    "ALL_VOICES",
    "AVG_WORDS_PER_MIN",
    "SAMPLE_RATE",
    "VOICES",
    "WAV_FLUSH_SAMPLES",
    "BookData",
    "Chapter",
    "add_common_args",
    "encode_mp3",
    "format_duration",
    "normalize_tts_text",
    "parse_chapter_selection",
    "parse_selection",
    "print_chapters",
    "print_voices",
    "run_conversion",
    "sanitize_filename",
    "split_into_chunks",
    "synthesize_chapter_to_wav",
]
