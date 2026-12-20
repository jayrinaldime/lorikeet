"""Strip inline numeric/author-year citations and superscript footnotes (off by default)."""

from __future__ import annotations

import re

_NUMERIC_CITATION_RE = re.compile(r"\s*\[\d+(?:\s*[-–,]\s*\d+)*\]")
_AUTHOR_YEAR_CITATION_RE = re.compile(
    r"\s*\([A-Z][A-Za-z-]+(?:\s+et\s+al\.)?(?:\s*(?:&|and)\s*[A-Z][A-Za-z-]+)?,\s*\d{4}[a-z]?(?:;\s*[^)]+)?\)"
)
_SUPERSCRIPT_FOOTNOTE_RE = re.compile(r"[¹²³⁴⁵⁶⁷⁸⁹⁰]+")


def apply(text: str) -> str:
    text = _NUMERIC_CITATION_RE.sub("", text)
    text = _AUTHOR_YEAR_CITATION_RE.sub("", text)
    text = _SUPERSCRIPT_FOOTNOTE_RE.sub("", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    text = re.sub(r" {2,}", " ", text)
    return text
