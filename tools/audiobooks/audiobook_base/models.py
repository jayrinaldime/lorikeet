"""Constants and data models shared by EPUB and PDF audiobook converters."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

from companion_pdf import VisualItem

_ROOT_SRC = Path(__file__).resolve().parents[3] / "src"
if _ROOT_SRC.is_dir() and str(_ROOT_SRC) not in sys.path:
    sys.path.insert(0, str(_ROOT_SRC))
try:
    from kokoro_voice.models.settings import ALL_VOICES, VOICES
except ImportError:
    from settings import ALL_VOICES, VOICES

SAMPLE_RATE = 24000
AVG_WORDS_PER_MIN = 155

__all__ = [
    "ALL_VOICES",
    "AVG_WORDS_PER_MIN",
    "SAMPLE_RATE",
    "VOICES",
    "BookData",
    "Chapter",
]


@dataclass
class Chapter:
    index: int
    title: str
    paragraphs: list[str]
    href: str = ""
    start_page: int = 0  # 1-indexed inclusive (PDF)
    end_page: int = 0  # 1-indexed inclusive (PDF)
    visuals: list[VisualItem] = field(default_factory=list)

    @property
    def word_count(self) -> int:
        return sum(len(p.split()) for p in self.paragraphs)

    @property
    def page_label(self) -> str:
        if self.start_page == 0 and self.end_page == 0:
            return ""
        if self.start_page == self.end_page:
            return f"p.{self.start_page}"
        return f"pp.{self.start_page}-{self.end_page}"


@dataclass
class BookData:
    title: str
    author: str
    chapters: list[Chapter]
    total_pages: int = 0
    cover_bytes: bytes | None = None
    cover_ext: str = ".jpg"

    @property
    def all_visuals(self) -> list[VisualItem]:
        return [v for ch in self.chapters for v in ch.visuals]
