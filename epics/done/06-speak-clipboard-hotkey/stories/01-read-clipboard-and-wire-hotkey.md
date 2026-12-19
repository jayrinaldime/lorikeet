# Story 06.01: Read Clipboard & Wire Global Hotkey

## Story
As a user, I want to press a hotkey from any app to speak whatever plain text is already on my clipboard, without needing Accessibility permissions.

## Scope / Technical Notes
- File: [`menubar.py`](../../../../menubar.py)
- Register `clipboard` hotkey via `HotkeyManager` (configurable in `menubar.json`).
- Read `NSPasteboard` string safely; skip if empty or whitespace-only.

## Acceptance Criteria
- [x] Works without macOS Accessibility permission.
- [x] Speaks plain-text clipboard contents using current voice and speed.
- [x] Silent no-op when clipboard is empty or holds non-text data (e.g., an image).

## Tests
- Manual cross-app smoke check.
