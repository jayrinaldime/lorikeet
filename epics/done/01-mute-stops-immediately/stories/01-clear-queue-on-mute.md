# Story 01.01: Immediately Stop Playback and Clear Queue on Mute

## Story
As a user, when I mute Kokoro Voice (via menu bar, `kokoro mute`, or socket), I want it to stop speaking immediately and clear anything waiting in the queue so I don't hear lingering audio.

## Scope / Technical Notes
- File: [`server.py`](../../../../server.py) (`cmd_settings_set`)
- When `isinstance(args.get("muted"), bool)` and `args["muted"] is True`, call `clear_all()`.
- Keep the Kokoro model loaded in memory.
- Calling mute while already muted or idle must remain a safe no-op.

## Acceptance Criteria
- [x] `settings_set {"muted": true}` calls `clear_all()` and saves `muted: true` to `settings.json`.
- [x] Currently playing `afplay` process is terminated immediately and pending/ready queues are emptied.
- [x] `settings_set {"muted": false}` saves `muted: false` without throwing errors or restarting the service.
- [x] Calling `settings_set {"muted": true}` while idle returns `{"ok": true, ...}` cleanly.

## Tests
- Unit test verifying `clear_all()` is called when transitioning `muted` to `true`, and not called when setting `muted: false`.
