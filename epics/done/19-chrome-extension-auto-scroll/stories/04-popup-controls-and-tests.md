# Story 19.04: Add Popup Auto-Scroll Controls and Tests

## Story
As a user, I want a simple toggle in the Chrome extension popup to opt into auto-scrolling for lazy-loaded pages and a button to stop an active reading session.

## Scope / Technical Notes
- Files: [`extension/popup.html`](../../../extension/popup.html), [`extension/popup.js`](../../../extension/popup.js), `tests/`
- Add an **Auto-scroll to load more** checkbox persisted in `chrome.storage.local` (default `false`).
- Add a **Stop Reading** button visible/enabled while an auto-scroll session is active.
- Display concise status (e.g., `"Reading (24 items)…"`, `"Stopped"`, `"Finished"`).
- Add automated server tests for the extended `GET /health` contract and run the full `pytest` suite.

## Acceptance Criteria
- [x] Checkbox state persists across popup opens/closes.
- [x] **Stop Reading** immediately halts the active tab's scroll loop.
- [x] `uv run pytest -v` passes all new and existing tests.
- [x] Manual smoke check passes on the `r/AskAChinese` Reddit thread.

## Tests
- `uv run pytest -v` + manual Chrome popup smoke check.
