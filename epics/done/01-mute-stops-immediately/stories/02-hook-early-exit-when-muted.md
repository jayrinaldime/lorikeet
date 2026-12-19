# Story 01.02: Exit Early in `speak_hook.py` When Muted

## Story
As a user, when Kokoro Voice is muted, I want the Antigravity Stop hook to exit immediately without reading transcripts or sending text over the Unix socket.

## Scope / Technical Notes
- File: [`speak_hook.py`](../../../../speak_hook.py)
- Add a tiny stdlib-only helper `is_muted()` reading `~/.kokoro-tts/settings.json`.
- Call `is_muted()` at the start of `main()` before reading `transcriptPath` or importing/calling `kokoro_client`.
- Missing, unreadable, or invalid JSON in `settings.json` returns `False` so the hook stays safe.

## Acceptance Criteria
- [x] When `settings.json` has `"muted": true`, `speak_hook.py` returns immediately without reading the transcript or calling `kokoro_client.call`.
- [x] When `settings.json` is missing or invalid, `speak_hook.py` proceeds normally.
- [x] Zero new dependencies added to `speak_hook.py` (stdlib only).

## Tests
- Unit test with `tmp_path` settings file verifying early return when muted and normal call when unmuted or missing.
