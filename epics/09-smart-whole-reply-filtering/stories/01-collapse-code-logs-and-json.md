# Story 09.01: Collapse Long Code Blocks, Stack Traces, and JSON Blobs

## Story
As a user in **Whole reply** mode, I don't want to sit through dozens of lines of raw code, stack traces, or JSON punctuation being read aloud.

## Scope / Technical Notes
- File: [`server.py`](../../../server.py) (`clean_text`)
- Replace fenced code blocks longer than N lines (default 3) with a short cue (e.g., `"code block omitted"`).
- Detect Python/JS tracebacks and dense JSON objects/arrays and collapse to `"stack trace omitted"` / `"JSON data omitted"`.

## Acceptance Criteria
- [ ] Long fenced code blocks collapse cleanly.
- [ ] Short inline `` `code` `` remains readable.
- [ ] Multi-line tracebacks and JSON blobs collapse cleanly.

## Tests
- Parameterized unit tests in `tests/test_server_units.py`.
