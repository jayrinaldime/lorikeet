"""Replace commit hashes, UUIDs, and long hex addresses with 'hash'."""

from __future__ import annotations

import re

_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_HEX_PREFIX_RE = re.compile(r"\b0x[0-9a-fA-F]{12,}\b")
_LONG_HEX_RE = re.compile(
    r"\b(?=[0-9a-fA-F]*[a-fA-F])(?=[0-9a-fA-F]*\d)[0-9a-fA-F]{12,}\b"
)


def apply(text: str) -> str:
    text = _UUID_RE.sub("hash", text)
    text = _HEX_PREFIX_RE.sub("hash", text)
    text = _LONG_HEX_RE.sub("hash", text)
    return text
