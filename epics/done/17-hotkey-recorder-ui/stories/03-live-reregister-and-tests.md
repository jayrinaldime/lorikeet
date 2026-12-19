# Story 17.03: Live Re-Registration, Conflict Rollback & Tests

## Story
As a user, I want my newly recorded shortcut to take effect immediately and safely roll back if another app already owns that combination.

## Scope / Technical Notes
- Files: `menubar.py`, `tests/test_hotkeys.py`
- On capture, attempt `HotkeyManager.register(name, new_combo, callback)`.
- If registration succeeds, call `save_hotkey(name, new_combo)` and update both the submenu label and the main menu item hint.
- If registration fails, re-register the previous binding and notify the user (without leaving the action unbound).
- Always re-register other paused Kokoro hotkeys when the panel closes.

## Acceptance Criteria
- [x] New binding works immediately in other apps without restarting `com.user.kokoro-menubar`.
- [x] Conflicting binding rolls back cleanly to the previous shortcut.
- [x] Unit tests for reverse-mapping, `save_hotkey()`, and conflict rollback pass via `uv run pytest -v`.
- [x] Manual cross-app smoke check passes.

## Tests
- `uv run pytest tests/test_hotkeys.py`.
