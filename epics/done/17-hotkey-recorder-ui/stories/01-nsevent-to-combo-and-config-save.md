# Story 17.01: Reverse Keycode/Modifier Formatter & `save_hotkey()`

## Story
As a developer, I want a clean helper to convert captured macOS key events into canonical shortcut strings and persist individual bindings without clobbering other `menubar.json` settings.

## Scope / Technical Notes
- File: `hotkeys.py`
- Add reverse keycode lookup (preferring canonical names over aliases like `enter`/`esc`/`backspace`).
- Add `combo_from_keycode(keycode: int, modifiers: int) -> str | None` matching `parse_hotkey()` rules.
- Add `save_hotkey(name: str, combo: str, path=DEFAULT_PREFS_PATH)` that merges into `data["hotkeys"]` while preserving `icon` and existing keys.

## Acceptance Criteria
- [x] Captured keycode + modifier mask round-trips cleanly through `parse_hotkey()`.
- [x] Unmodified non-function keys and unknown keycodes return `None`.
- [x] `save_hotkey()` preserves `icon` and sibling hotkeys in `menubar.json`, and handles missing/invalid files safely.

## Tests
- Pure unit tests in `tests/test_hotkeys.py`.
