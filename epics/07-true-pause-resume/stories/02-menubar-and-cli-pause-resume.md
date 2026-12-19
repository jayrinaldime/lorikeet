# Story 07.02: Expose Pause / Resume in Menu Bar and CLI

## Story
As a user, I want a Pause / Resume button in the menu bar and `kokoro pause` / `kokoro resume` CLI commands.

## Scope / Technical Notes
- Files: [`menubar.py`](../../../menubar.py), [`deploy/kokoro`](../../../deploy/kokoro)
- Menu item label toggles between **Pause** and **Resume** based on server status.
- Optional hotkey slot in `menubar.json` using Epic 02's `HotkeyManager`.

## Acceptance Criteria
- [ ] `kokoro pause` and `kokoro resume` work reliably.
- [ ] Menu bar label reflects live paused state.

## Tests
- Manual smoke check.
