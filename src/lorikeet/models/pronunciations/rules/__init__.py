"""Built-in TTS normalization rule registry and default enablement flags."""

from __future__ import annotations

from collections.abc import Callable

from . import (
    citations,
    code_identifiers,
    commit_hashes,
    filenames,
    references,
    roman_headings,
    units_and_ranges,
    version_numbers,
)

DEFAULT_RULES: dict[str, bool] = {
    "roman_headings": True,
    "references": True,
    "version_numbers": True,
    "units_and_ranges": True,
    "commit_hashes": True,
    "filenames": True,
    "code_identifiers": True,
    "citations": False,
}

# Ordered so references (e.g. 'Ch. VII' -> 'Chapter VII') run before roman_headings.
RULE_FUNCS: list[tuple[str, Callable[[str], str]]] = [
    ("citations", citations.apply),
    ("commit_hashes", commit_hashes.apply),
    ("references", references.apply),
    ("roman_headings", roman_headings.apply),
    ("version_numbers", version_numbers.apply),
    ("units_and_ranges", units_and_ranges.apply),
    ("filenames", filenames.apply),
    ("code_identifiers", code_identifiers.apply),
]
