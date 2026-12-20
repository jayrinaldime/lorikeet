"""Expand abbreviated document references (e.g. 'Fig. 3' -> 'Figure 3', 'Ch. VII' -> 'Chapter VII')."""

from __future__ import annotations

import re

_REF_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bFigs?\.\s*(?=\d|\()", re.IGNORECASE), "Figure "),
    (re.compile(r"\b(?:Tbl|Tab)\.\s*(?=\d|\()", re.IGNORECASE), "Table "),
    (re.compile(r"\bEq\.\s*\((\d+(?:\.\d+)*)\)", re.IGNORECASE), r"Equation \1"),
    (re.compile(r"\bEq\.\s*(?=\d)", re.IGNORECASE), "Equation "),
    (
        re.compile(r"\b(?:Ch|Chap)\.\s*(?=\d|[IVXLCDM]+\b)", re.IGNORECASE),
        "Chapter ",
    ),
    (re.compile(r"\bSec\.\s*(?=\d|[IVXLCDM]+\b)", re.IGNORECASE), "Section "),
]


def apply(text: str) -> str:
    for pattern, repl in _REF_PATTERNS:
        text = pattern.sub(repl, text)
    return text
