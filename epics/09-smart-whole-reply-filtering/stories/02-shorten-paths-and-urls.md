# Story 09.02: Shorten Long File Paths and Bare URLs

## Story
As a user, I want `/Volumes/Untitled/project/tts_test/server.py` spoken as `server.py` and bare URLs spoken by domain instead of reading every slash and query parameter.

## Scope / Technical Notes
- File: [`server.py`](../../../server.py) (`clean_text`)
- Replace deep absolute paths (3+ segments) with basename.
- Keep Markdown link text `[label](url)` → `label`; reduce bare `https://example.com/very/long?x=1` → `example.com`.

## Acceptance Criteria
- [ ] Long paths speak only the filename.
- [ ] Bare URLs speak only the hostname/domain.
- [ ] Markdown links preserve readable link labels.

## Tests
- Unit tests in `tests/test_server_units.py`.
