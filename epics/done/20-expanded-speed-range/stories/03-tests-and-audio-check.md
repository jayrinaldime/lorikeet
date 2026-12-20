# Story 20.03: Tests & Audio Verification

## Story
As a maintainer, I want automated coverage for the expanded speed bounds and a quick manual check of audio quality at the new extremes.

## Scope / Technical Notes
- Update [`tests/test_speed_hotkeys.py`](../../../../tests/test_speed_hotkeys.py) for `0.25` and `3.0` boundaries.
- Update [`tests/test_settings_window.py`](../../../../tests/test_settings_window.py) for `0.25×`, `0.75×`, `2.5×`, `3×` labels and clamping.
- Update or add assertions in [`tests/test_server_units.py`](../../../../tests/test_server_units.py) for `clamp_speed` at `0.1 → 0.25`, `0.25`, `3.0`, and `4.0 → 3.0`.

## Acceptance Criteria
- [x] All updated and existing tests pass with `uv run pytest -v`.
- [x] `uv run python -m py_compile` passes on all changed files.
- [x] Manual macOS smoke check notes cover audio quality at `0.25×`/`0.5×`/`0.75×` (Japanese) and `2.5×`/`3×` (English).

## Tests
- `uv run pytest -v`
