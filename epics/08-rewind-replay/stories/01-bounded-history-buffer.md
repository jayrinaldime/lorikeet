# Story 08.01: Bounded Recent-Speech History Buffer

## Story
As a developer, I want the server to retain the last N spoken items in memory so replay/rewind works without accumulating files on disk.

## Scope / Technical Notes
- File: [`server.py`](../../../server.py)
- Use `collections.deque(maxlen=10)` storing `{id, text, chunks, voice, speed, timestamp}`.
- Append whenever `enqueue()` adds a non-empty speech item (avoid duplicating when `replay` re-enqueues an existing item).

## Acceptance Criteria
- [ ] Keeps at most `maxlen` recent items (oldest evicted automatically).
- [ ] Replaying an item does not spam duplicate copies into history.
- [ ] Clearing the queue via `stop` does **not** wipe history (so you can stop and still replay what you missed).

## Tests
- Unit tests in `tests/test_server_units.py`.
