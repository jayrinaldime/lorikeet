# Story 07.01: Server `pause`, `resume`, and `toggle_pause` Commands

## Story
As a user, I want to pause the audio right where it is and resume later without losing the rest of the queue.

## Scope / Technical Notes
- File: [`server.py`](../../../server.py)
- Use `signal.SIGSTOP` / `signal.SIGCONT` on `current_player` plus a `threading.Event` so queued chunks wait while paused.
- Ensure `clear_all()` cleanly resets `paused` and terminates any stopped process without deadlocking.

## Acceptance Criteria
- [ ] `pause` halts the active `afplay` process and holds pending/ready chunks.
- [ ] `resume` continues the exact paused audio and resumes draining the queue.
- [ ] `stop` while paused unfreezes/kills the process cleanly and clears the queue.
- [ ] Repeated `pause` or `resume` calls are idempotent no-ops.

## Tests
- Mocked engine tests in `tests/test_engine_and_socket.py`.
