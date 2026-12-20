# Story 15.04: HTTP Security Tests & Setup Docs

## Story
As a developer, I want automated security checks and concise install docs for the Chrome extension.

## Scope / Technical Notes
- Files: `tests/test_http_api.py`, [`README.md`](../../../../README.md)

## Acceptance Criteria
- [x] Tests cover `401` on missing/wrong token, `200` on valid token, absent CORS header, and oversized request body.
- [x] `README.md` explains how to load `extension/` unpacked and configure the token via `kokoro token`.

## Tests
- `uv run pytest tests/test_http_api.py`.
