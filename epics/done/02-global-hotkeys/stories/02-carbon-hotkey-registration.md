# Story 02.02: Register Global Hotkeys via Carbon `RegisterEventHotKey`

## Story
As a user, I want my TTS shortcuts to work from every application without granting extra Accessibility permissions or running another background daemon.

## Scope / Technical Notes
- File: `hotkeys.py`
- Implement a small `HotkeyManager` using Carbon `RegisterEventHotKey` / `UnregisterEventHotKey` and an event handler.
- Provide `register(name, combo, callback)` and `unregister_all()`.
- Keep it reusable so Epics 03, 06, and 11 can register additional shortcuts later with one line.

## Acceptance Criteria
- [x] Registers hotkeys globally and invokes callbacks regardless of focused application.
- [x] Does not require macOS Accessibility permission.
- [x] Handles registration failure (e.g., combo already taken by another app) by logging a warning and continuing safely.
- [x] `unregister_all()` cleans up cleanly on app exit.

## Tests
- Manual check across multiple apps (Carbon registration requires an active macOS event loop).
