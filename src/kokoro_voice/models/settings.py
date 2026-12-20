"""Service settings model, voice catalog, and voice/speed resolution."""

from __future__ import annotations

import json
from pathlib import Path

SETTINGS_PATH = Path.home() / ".kokoro-tts" / "settings.json"
DEFAULTS: dict = {
    "voice": "af_heart",
    "speed": 1.0,
    "muted": False,
    "mode": "summary",
    "voice_sources": {},
}
MODES = ("summary", "full")

VOICES: dict[str, list[str]] = {
    "American English (female)": [
        "af_heart",
        "af_alloy",
        "af_aoede",
        "af_bella",
        "af_jessica",
        "af_kore",
        "af_nicole",
        "af_nova",
        "af_river",
        "af_sarah",
        "af_sky",
    ],
    "American English (male)": [
        "am_adam",
        "am_echo",
        "am_eric",
        "am_fenrir",
        "am_liam",
        "am_michael",
        "am_onyx",
        "am_puck",
        "am_santa",
    ],
    "British English (female)": ["bf_alice", "bf_emma", "bf_isabella", "bf_lily"],
    "British English (male)": ["bm_daniel", "bm_fable", "bm_george", "bm_lewis"],
}
ALL_VOICES = [v for vs in VOICES.values() for v in vs]


def load_settings(path: Path | None = None) -> dict:
    target = path if path is not None else SETTINGS_PATH
    try:
        return {**DEFAULTS, **json.loads(target.read_text())}
    except Exception:
        return dict(DEFAULTS)


def save_settings(settings: dict, path: Path | None = None) -> None:
    target = path if path is not None else SETTINGS_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(settings, indent=2))


def clamp_speed(value, fallback: float) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return max(0.5, min(2.5, float(value)))
    return fallback


def resolve_voice(args: dict, settings: dict, source: str | None = None) -> str:
    """Resolve the voice for a request.

    Precedence:
      1. Explicit valid ``args['voice']``
      2. Valid ``settings['voice_sources'][source]``
      3. Valid ``settings['voice']`` (else ``DEFAULTS['voice']``)
    """
    explicit = args.get("voice")
    if explicit in ALL_VOICES:
        return explicit
    voice_sources = settings.get("voice_sources")
    if source and isinstance(voice_sources, dict):
        mapped = voice_sources.get(source)
        if mapped in ALL_VOICES:
            return mapped
    fallback = settings.get("voice")
    return fallback if fallback in ALL_VOICES else DEFAULTS["voice"]
