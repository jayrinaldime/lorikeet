"""Expand technical units and numeric ranges (e.g. '10–20ms' -> '10 to 20 milliseconds')."""

from __future__ import annotations

import re

_UNIT_NAMES: dict[str, str] = {
    "ns": "nanoseconds",
    "us": "microseconds",
    "µs": "microseconds",
    "μs": "microseconds",
    "ms": "milliseconds",
    "kB": "kilobytes",
    "KB": "kilobytes",
    "MB": "megabytes",
    "GB": "gigabytes",
    "TB": "terabytes",
    "PB": "petabytes",
    "Hz": "hertz",
    "kHz": "kilohertz",
    "MHz": "megahertz",
    "GHz": "gigahertz",
    "kbps": "kilobits per second",
    "Mbps": "megabits per second",
    "Gbps": "gigabits per second",
    "KB/s": "kilobytes per second",
    "MB/s": "megabytes per second",
    "GB/s": "gigabytes per second",
    "px": "pixels",
}

_UNIT_ALT = "|".join(re.escape(u) for u in sorted(_UNIT_NAMES, key=len, reverse=True))
_UNIT_RANGE_RE = re.compile(
    rf"\b(\d+(?:\.\d+)?)\s*[–—-]\s*(\d+(?:\.\d+)?)\s*({_UNIT_ALT})\b"
)
_UNIT_SINGLE_RE = re.compile(rf"\b(\d+(?:\.\d+)?)\s*({_UNIT_ALT})\b")


def apply(text: str) -> str:
    text = _UNIT_RANGE_RE.sub(
        lambda m: f"{m.group(1)} to {m.group(2)} {_UNIT_NAMES[m.group(3)]}",
        text,
    )
    text = _UNIT_SINGLE_RE.sub(
        lambda m: f"{m.group(1)} {_UNIT_NAMES[m.group(2)]}",
        text,
    )
    return text
