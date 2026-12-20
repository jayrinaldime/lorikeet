"""Persistence helpers for menu-bar UI preferences (~/.kokoro-tts/menubar.json)."""

from __future__ import annotations

import json
from pathlib import Path

PREFS_PATH = Path.home() / ".kokoro-tts" / "menubar.json"
DEFAULT_ICON = "mouth.fill"


def _read_prefs(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_prefs(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))


def load_icon_choice(path: Path | None = None) -> str:
    target = path if path is not None else PREFS_PATH
    val = _read_prefs(target).get("icon", DEFAULT_ICON)
    return val if isinstance(val, str) and val else DEFAULT_ICON


def save_icon_choice(name: str, path: Path | None = None) -> None:
    target = path if path is not None else PREFS_PATH
    data = _read_prefs(target)
    data["icon"] = name
    _write_prefs(target, data)


def load_selection_interrupt(path: Path | None = None) -> bool:
    target = path if path is not None else PREFS_PATH
    val = _read_prefs(target).get("selection_interrupt", True)
    return val if isinstance(val, bool) else True


def save_selection_interrupt(enabled: bool, path: Path | None = None) -> None:
    target = path if path is not None else PREFS_PATH
    data = _read_prefs(target)
    data["selection_interrupt"] = bool(enabled)
    _write_prefs(target, data)
