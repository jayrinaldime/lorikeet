# Story 10.01: Set Up `pytest` and Pure Unit Tests for `server.py`

## Story
As a developer, I want `uv run pytest` ready out of the box with unit tests covering `server.py`'s pure helper functions.

## Scope / Technical Notes
- Files: `pyproject.toml`, `tests/test_server_units.py`
- Cover `clean_text`, `split_chunks`, `pick_text`, `_speed`, `load_settings`/`save_settings` (with `tmp_path`), and `dispatch` validation/errors.

## Acceptance Criteria
- [ ] `pytest` installed in dev group (`uv run pytest` runs cleanly).
- [ ] All core pure functions in `server.py` have passing tests with no model load.

## Tests
- `uv run pytest tests/test_server_units.py`.
