# Story 01.04: Automated Tests for Immediate Mute Behavior

## Story
As a developer, I want automated `pytest` tests verifying immediate mute clearing, request rejection, and hook short-circuiting so regressions are caught automatically.

## Scope / Technical Notes
- Files: `tests/test_server_units.py`, `tests/test_speak_hook.py`
- Use `tmp_path` and monkeypatching so no model is loaded and no real `afplay` process runs.

## Acceptance Criteria
- [x] Test that `dispatch(b'{"cmd":"settings_set","muted":true}')` calls `clear_all()`.
- [x] Test that `cmd_reply` while muted returns `{"status": "muted"}` and skips `enqueue()`.
- [x] Test that `speak_hook.main()` skips transcript reading and socket call when `muted: true`.
- [x] `uv run pytest` passes in < 2 seconds.

## Tests
- Self-verified via `uv run pytest`.
