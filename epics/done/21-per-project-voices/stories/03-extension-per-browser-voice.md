# Story 03: Per-Browser Voice Selector in Chrome Extension

## Acceptance Criteria
- [x] Loopback HTTP server exposes authenticated `GET /voices` returning `voices` groups and `default_voice`.
- [x] Extension popup displays a Voice dropdown (populated from `GET /voices` with Default option) and a Preview button, persisted per browser in `chrome.storage.local`.
- [x] `background.js` sends the saved `voice` in `POST /speak` for selection, page, and auto-scroll reading (and omits it when set to Default).
