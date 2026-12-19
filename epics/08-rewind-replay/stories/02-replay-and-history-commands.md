# Story 08.02: `history` and `replay` Socket Commands

## Story
As a user, I want to list recent replies and replay either the last reply, a specific older entry, or step back by chunk.

## Scope / Technical Notes
- File: [`server.py`](../../../server.py)
- `history`: returns list of `{index, preview, chunks, timestamp}`.
- `replay`: supports `index` (default `0`), `chunk_offset` (optional), and `interrupt` (optional bool).

## Acceptance Criteria
- [ ] `history` returns newest-first previews truncated safely for display.
- [ ] `replay` re-enqueues the selected item cleanly and returns `{"status": "replaying", ...}`.
- [ ] Empty history or out-of-range index returns a clear `{"ok": false, "error": ...}` or `{"status": "empty"}`.

## Tests
- Unit/socket tests in `tests/test_engine_and_socket.py`.
