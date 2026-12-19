# Story 05.02: Backlog-Only Skip Command

## Story
As a user, I want a way to drop everything waiting in the queue while letting the current sentence finish naturally.

## Scope / Technical Notes
- Files: [`server.py`](../../../server.py), [`deploy/kokoro`](../../../deploy/kokoro)
- Add `clear_queue` command that clears `pending` and `audio_q` without killing `current_player`.
- Keep `stop` (and `kokoro skip`) cutting off immediately as before, or add `kokoro clear` / `kokoro skip-backlog`.

## Acceptance Criteria
- [ ] `clear_queue` drops pending chunks and pre-generated ready audio.
- [ ] Currently playing `afplay` process continues until it finishes.
- [ ] New replies queued afterward play normally.

## Tests
- Mocked engine test in `tests/test_engine_and_socket.py`.
