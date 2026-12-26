"""Split camelCase, PascalCase, and snake_case identifiers into spoken words."""

from __future__ import annotations

import re

# Well-known mixed-case brand names, products, and scientific/unit symbols
# that TTS engines already pronounce naturally and should not be split.
_PRESERVE_WORDS: frozenset[str] = frozenset(
    {
        # Apple / OS / platforms
        "iPhone",
        "iPhones",
        "iPad",
        "iPads",
        "iPod",
        "iMac",
        "iCloud",
        "iOS",
        "iPadOS",
        "macOS",
        "watchOS",
        "tvOS",
        "visionOS",
        "AirPods",
        "AirDrop",
        "AppKit",
        "SwiftUI",
        "Xcode",
        "FaceTime",
        "HomeKit",
        "CarPlay",
        "TestFlight",
        # Tech / dev brands
        "GitHub",
        "GitLab",
        "BitBucket",
        "JavaScript",
        "TypeScript",
        "CoffeeScript",
        "PowerShell",
        "OpenAI",
        "ChatGPT",
        "DeepMind",
        "YouTube",
        "LinkedIn",
        "TikTok",
        "WhatsApp",
        "WeChat",
        "PayPal",
        "eBay",
        "OneDrive",
        "SharePoint",
        "WordPress",
        "PostgreSQL",
        "MySQL",
        "SQLite",
        "MongoDB",
        "DynamoDB",
        "DuckDB",
        "GraphQL",
        "PyTorch",
        "TensorFlow",
        "FastAPI",
        "NumPy",
        "SciPy",
        "OpenCV",
        "OpenGL",
        "WebGL",
        "WebRTC",
        "WebSocket",
        "WebSockets",
        "WebAssembly",
        "DevTools",
        "CloudFlare",
        "DigitalOcean",
        "StackOverflow",
        "PlayStation",
        "SpaceX",
        "FedEx",
        "MasterCard",
        "LaTeX",
        "KaTeX",
        "BibTeX",
        "McDonald",
        "McDonalds",
        # Degrees, science, and common mixed-case units/terms
        "PhD",
        "MSc",
        "BSc",
        "mRNA",
        "dB",
        "kPa",
        "mAh",
        "kWh",
        "MWh",
        "GWh",
        "mW",
        "kW",
        "MW",
        "GW",
        "mA",
        "mV",
        "kV",
        "mL",
        "dL",
        "cL",
        "pH",
        "eBook",
        "eBooks",
        "eMail",
        "eCommerce",
    }
)

_TOKEN_RE = re.compile(r"\b[A-Za-z0-9_]+\b")
_NUM_UNIT_RE = re.compile(r"^\d+([A-Za-z]+)$")
_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
_ACRONYM_BOUNDARY_RE = re.compile(r"([A-Z]+)([A-Z][a-z])")
_UNDERSCORE_RE = re.compile(r"_+")


def _split_identifier(token: str, skip_lower: frozenset[str] = frozenset()) -> str:
    if token in _PRESERVE_WORDS or token.lower() in skip_lower:
        return token

    num_unit = _NUM_UNIT_RE.match(token)
    if num_unit and num_unit.group(1) in _PRESERVE_WORDS:
        return token

    has_underscore = "_" in token
    has_camel = bool(
        _CAMEL_BOUNDARY_RE.search(token) or _ACRONYM_BOUNDARY_RE.search(token)
    )
    if not has_underscore and not has_camel:
        return token

    if has_underscore:
        parts = [p for p in _UNDERSCORE_RE.split(token) if p]
        if not parts:
            return token
        spoken_parts = []
        for part in parts:
            if part in _PRESERVE_WORDS or part.lower() in skip_lower:
                spoken_parts.append(part)
            else:
                part = _ACRONYM_BOUNDARY_RE.sub(r"\1 \2", part)
                part = _CAMEL_BOUNDARY_RE.sub(r"\1 \2", part)
                spoken_parts.append(part)
        return " ".join(spoken_parts)

    out = _ACRONYM_BOUNDARY_RE.sub(r"\1 \2", token)
    out = _CAMEL_BOUNDARY_RE.sub(r"\1 \2", out)
    return out


def apply(text: str, *, skip_lower: frozenset[str] = frozenset()) -> str:
    return _TOKEN_RE.sub(lambda m: _split_identifier(m.group(0), skip_lower), text)
