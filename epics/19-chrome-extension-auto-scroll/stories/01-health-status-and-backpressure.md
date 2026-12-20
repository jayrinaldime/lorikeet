# Story 19.01: Expose Queue Depth and Stop Epoch on `GET /health`

## Story
As the Chrome extension, I need lightweight playback status from the local HTTP server so I know when to scroll for the next batch and when the user has stopped or muted playback.

## Scope / Technical Notes
- File: [`src/kokoro_voice/controllers/server.py`](../../../src/kokoro_voice/controllers/server.py)
- Keep `GET /health` backward compatible (`{"ok": true, ...}`).
- Add:
  - `queue_depth`: total pending + ready chunks currently queued (int).
  - `playing`: whether audio playback is currently active (bool).
  - `muted`: current effective mute state (bool).
  - `stop_epoch`: monotonically increasing integer incremented whenever `stop` / `clear_all` runs or mute engages.

## Acceptance Criteria
- [ ] `GET /health` still returns HTTP 200 with `"ok": true`.
- [ ] `queue_depth`, `playing`, `muted`, and `stop_epoch` reflect live server state accurately.
- [ ] Calling `stop` or enabling mute increments `stop_epoch`.

## Tests
- Unit/integration tests in `tests/` exercising `GET /health` during idle, queued, stopped, and muted states.
