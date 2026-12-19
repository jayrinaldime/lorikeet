# Story 09.03: Filter Toggles & Unit Tests

## Story
As a user, I want to disable any noisy-content filter if I ever want verbatim reading.

## Scope / Technical Notes
- Files: [`server.py`](../../../server.py), `tests/test_server_units.py`
- Store filter booleans in `settings.json` with safe defaults.

## Acceptance Criteria
- [ ] Turning off a filter restores verbatim text for that category.
- [ ] Missing `filters` key defaults all filters cleanly without breaking existing `settings.json`.

## Tests
- Unit tests in `tests/test_server_units.py`.
