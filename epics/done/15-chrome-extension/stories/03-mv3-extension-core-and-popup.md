# Story 15.03: MV3 Chrome Extension Core & Popup UI

## Story
As a user, I want to right-click or use the toolbar popup in Chrome to read a selected snippet or the entire article aloud.

## Scope / Technical Notes
- Folder: `extension/`
- Files: `manifest.json`, `background.js`, `extract.js`, `popup.html`, `popup.js`, `popup.css`, optional `lib/Readability.js`.
- Store token and port in `chrome.storage.local`.

## Acceptance Criteria
- [x] Context menus: **Read selection with Kokoro** and **Read page with Kokoro**.
- [x] Popup allows entering token/port and shows connection status via `GET /health`.
- [x] Article extraction strips obvious navigation/chrome when reading a full page.

## Tests
- Manual end-to-end test in Chrome.
