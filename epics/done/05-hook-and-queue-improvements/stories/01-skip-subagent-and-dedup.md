# Story 05.01: Skip Subagent Turns & Deduplicate Replies

## Story
As a user, I don't want duplicate replies or noisy subagent turns spoken aloud.

## Scope / Technical Notes
- File: [`speak_hook.py`](../../../speak_hook.py)
- Hash the extracted reply text (SHA-256) and skip if identical to the last sent hash.
- Inspect hook payload/metadata to skip subagent turns where identifiable.

## Acceptance Criteria
- [x] Identical consecutive reply is skipped without calling the socket.
- [x] Distinct reply updates the stored hash and is sent normally.
- [x] Subagent turns are ignored when flagged in the hook payload.

## Tests
- Unit tests in `tests/test_speak_hook.py`.
