# Story 02.01: Hotkey String Parser & Config Schema

## Story
As a developer, I want a clean parser and config schema for shortcut strings so hotkeys can be configured in `~/.kokoro-tts/menubar.json` without hardcoding key codes in `menubar.py`.

## Scope / Technical Notes
- File: `hotkeys.py`
- Parse human-readable strings like `"ctrl+opt+s"` into `(keycode, modifier_mask)`.
- Support modifier aliases (`ctrl`/`control`, `opt`/`alt`/`option`, `cmd`/`command`, `shift`) and standard letter/digit/punctuation/special keys.
- Load from `~/.kokoro-tts/menubar.json` with sensible defaults (`stop`: `ctrl+opt+s`, `mute`: `ctrl+opt+m`).

## Acceptance Criteria
- [ ] Valid shortcut strings parse to the expected macOS virtual keycode and Carbon modifier mask.
- [ ] Invalid strings raise `ValueError` or return `None` with a clear error message.
- [ ] Missing `hotkeys` key in `menubar.json` falls back to defaults without breaking existing `icon` preference.

## Tests
- Pure unit tests in `tests/test_hotkeys.py`.
