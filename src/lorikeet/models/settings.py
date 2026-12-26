"""Service settings model, voice catalog, and voice/speed resolution."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

SETTINGS_PATH = Path.home() / ".lorikeet" / "settings.json"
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
    "project_voice_auto": True,
    "voice_projects": {},
    "auto_project_voices": {},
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

_ENGLISH_GROUPS = (
    "British English (female)",
    "American English (male)",
    "American English (female)",
    "British English (male)",
)


def _build_interleaved_english_voices() -> tuple[str, ...]:
    """Interleave English voices across accent and gender for high-contrast auto-assignment."""
    lists = [list(VOICES[g]) for g in _ENGLISH_GROUPS if g in VOICES]
    result: list[str] = []
    idx = 0
    while True:
        added = False
        for group in lists:
            if idx < len(group):
                result.append(group[idx])
                added = True
        if not added:
            break
        idx += 1
    return tuple(result)


ENGLISH_VOICES_INTERLEAVED = _build_interleaved_english_voices()


def normalize_project_path(path: str | None) -> str | None:
    """Normalize a project directory path; return None for empty, root, or $HOME."""
    if not isinstance(path, str):
        return None
    raw = path.strip()
    if not raw:
        return None
    resolved = os.path.realpath(os.path.expanduser(raw))
    if len(resolved) > 1 and resolved.endswith(os.sep):
        resolved = resolved.rstrip(os.sep)
    home = os.path.realpath(str(Path.home()))
    if resolved in ("/", home):
        return None
    return resolved


def assign_project_voice(project: str, settings: dict) -> str:
    """Return or assign a persistent, high-contrast English voice for ``project``.

    Mutates ``settings['auto_project_voices']`` when a new assignment is created.
    """
    auto_map = settings.get("auto_project_voices")
    if not isinstance(auto_map, dict):
        auto_map = {}
        settings["auto_project_voices"] = auto_map

    existing = auto_map.get(project)
    if existing in ALL_VOICES:
        return existing

    used: set[str] = set()
    default_voice = settings.get("voice")
    if default_voice in ALL_VOICES:
        used.add(default_voice)
    manual = settings.get("voice_projects")
    if isinstance(manual, dict):
        used.update(v for v in manual.values() if v in ALL_VOICES)
    used.update(v for v in auto_map.values() if v in ALL_VOICES)

    for candidate in ENGLISH_VOICES_INTERLEAVED:
        if candidate not in used:
            auto_map[project] = candidate
            return candidate

    digest = hashlib.sha256(project.encode("utf-8")).digest()
    chosen = ENGLISH_VOICES_INTERLEAVED[
        int.from_bytes(digest[:4], "big") % len(ENGLISH_VOICES_INTERLEAVED)
    ]
    auto_map[project] = chosen
    return chosen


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


def resolve_voice(
    args: dict,
    settings: dict,
    source: str | None = None,
    project: str | None = None,
) -> str:
    """Resolve the voice for a request.

    Precedence:
      1. Explicit valid ``args['voice']``
      2. Valid ``settings['voice_projects'][project]`` (manual pin)
      3. Valid ``settings['auto_project_voices'][project]`` (when ``project_voice_auto`` is True)
      4. Valid ``settings['voice_sources'][source]``
      5. Valid ``settings['voice']`` (else ``DEFAULTS['voice']``)
    """
    explicit = args.get("voice")
    if explicit in ALL_VOICES:
        return explicit
    norm_project = normalize_project_path(project) if project else None
    if norm_project:
        voice_projects = settings.get("voice_projects")
        if isinstance(voice_projects, dict):
            pinned = voice_projects.get(norm_project)
            if pinned in ALL_VOICES:
                return pinned
        if settings.get("project_voice_auto", DEFAULTS["project_voice_auto"]):
            auto_voices = settings.get("auto_project_voices")
            if isinstance(auto_voices, dict):
                auto_mapped = auto_voices.get(norm_project)
                if auto_mapped in ALL_VOICES:
                    return auto_mapped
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
