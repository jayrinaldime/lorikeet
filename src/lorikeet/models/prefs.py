"""Persistence helpers for menu-bar UI preferences (~/.lorikeet/menubar.json)."""

from __future__ import annotations

import json
from pathlib import Path

PREFS_PATH = Path.home() / ".lorikeet" / "menubar.json"


def _read_prefs(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_prefs(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))


def load_selection_interrupt(path: Path | None = None) -> bool:
    target = path if path is not None else PREFS_PATH
    val = _read_prefs(target).get("selection_interrupt", True)
    return val if isinstance(val, bool) else True


def save_selection_interrupt(enabled: bool, path: Path | None = None) -> None:
    target = path if path is not None else PREFS_PATH
    data = _read_prefs(target)
    data["selection_interrupt"] = bool(enabled)
    _write_prefs(target, data)
