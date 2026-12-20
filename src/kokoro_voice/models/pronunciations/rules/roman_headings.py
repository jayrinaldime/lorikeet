"""Convert Roman numeral headings (e.g. 'Chapter IV' -> 'Chapter 4')."""

from __future__ import annotations

import re

_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_ROMAN_HEADING_RE = re.compile(
    r"\b(Chapter|Part|Section|Book|Act|Volume)\s+(M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))\b",
    re.IGNORECASE,
)


def _roman_to_int(s: str) -> int:
    total = 0
    prev = 0
    for ch in reversed(s):
        val = _ROMAN_VALUES[ch]
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total


def apply(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        keyword, roman = match.group(1), match.group(2)
        if not roman or not roman.isupper():
            return match.group(0)
        return f"{keyword} {_roman_to_int(roman)}"

    return _ROMAN_HEADING_RE.sub(repl, text)
