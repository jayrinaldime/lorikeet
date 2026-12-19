# Story 02.04: Hotkey Tests & Cross-App Smoke Checklist

## Story
As a developer, I want automated tests for shortcut parsing/config and a repeatable manual check across apps before shipping global hotkeys.

## Scope / Technical Notes
- File: `tests/test_hotkeys.py`
- Verify parser edge cases, duplicate modifiers, unknown keys, and config fallback behavior.

## Acceptance Criteria
- [x] `uv run pytest tests/test_hotkeys.py` passes.
- [x] Manual checklist passed in Finder, Chrome/browser, and Antigravity.

## Tests
- `uv run pytest tests/test_hotkeys.py`.
