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
    "cjk_mode": "auto",
    "cjk_han_default": "ja",
    "ja_voice": "jf_alpha",
    "zh_voice": "zf_xiaobei",
    "voice_sources": {},
}
MODES = ("summary", "full")
CJK_MODES = ("auto", "skip")
CJK_HAN_DEFAULTS = ("ja", "zh")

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
    "Japanese (female)": [
        "jf_alpha",
        "jf_gongitsune",
        "jf_nezumi",
        "jf_tebukuro",
    ],
    "Japanese (male)": ["jm_kumo"],
    "Mandarin Chinese (female)": [
        "zf_xiaobei",
        "zf_xiaoni",
        "zf_xiaoxiao",
        "zf_xiaoyi",
    ],
    "Mandarin Chinese (male)": [
        "zm_yunjian",
        "zm_yunxi",
        "zm_yunxia",
        "zm_yunyang",
    ],
}
ALL_VOICES = [v for vs in VOICES.values() for v in vs]
JA_VOICES = tuple(VOICES["Japanese (female)"] + VOICES["Japanese (male)"])
ZH_VOICES = tuple(
    VOICES["Mandarin Chinese (female)"] + VOICES["Mandarin Chinese (male)"]
)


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


MIN_SPEED = 0.25
MAX_SPEED = 3.0


def clamp_speed(value, fallback: float) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return max(MIN_SPEED, min(MAX_SPEED, float(value)))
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


def resolve_lang_voice(lang: str, default_voice: str, settings: dict) -> str:
    """Resolve the voice to use for a segmented script run (``'default'``, ``'ja'``, or ``'zh'``)."""
    if lang == "ja":
        if default_voice in JA_VOICES:
            return default_voice
        candidate = settings.get("ja_voice")
        return candidate if candidate in JA_VOICES else DEFAULTS["ja_voice"]
    if lang == "zh":
        if default_voice in ZH_VOICES:
            return default_voice
        candidate = settings.get("zh_voice")
        return candidate if candidate in ZH_VOICES else DEFAULTS["zh_voice"]
    return default_voice
