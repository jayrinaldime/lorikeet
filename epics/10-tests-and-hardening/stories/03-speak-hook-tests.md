# Story 10.03: Unit Tests for `speak_hook.py`

## Story
As a developer, I want tests verifying transcript parsing, truncated-field fallback, tool-call skipping, and muted early exit.

## Scope / Technical Notes
- File: `tests/test_speak_hook.py`
- Build sample `transcript.jsonl` and `transcript_full.jsonl` files in `tmp_path`.

## Acceptance Criteria
- [ ] Picks the last final `PLANNER_RESPONSE` without `tool_calls`.
- [ ] Falls back to `transcript_full.jsonl` when `content` is in `truncated_fields`.
- [ ] Handles malformed JSON lines and missing files silently.
- [ ] Exits early when `muted: true` (after Epic 01).

## Tests
- `uv run pytest tests/test_speak_hook.py`.
