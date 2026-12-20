"""Speak semantic version numbers naturally (e.g. 'v1.2.3' -> 'version 1 point 2 point 3')."""

from __future__ import annotations

import re

_VERSION_RE = re.compile(r"\bv(\d+(?:\.\d+)+)\b")


def apply(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        spoken = " point ".join(match.group(1).split("."))
        return f"version {spoken}"

    return _VERSION_RE.sub(repl, text)
