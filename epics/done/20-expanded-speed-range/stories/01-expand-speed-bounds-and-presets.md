# Story 20.01: Expand Speed Bounds & Preset List

## Story
As a user learning Japanese (or skimming long English text), I want playback speeds down to `0.25×` and up to `3×` accepted and exposed as presets.

## Scope / Technical Notes
- [`src/kokoro_voice/models/settings.py`](../../../../src/kokoro_voice/models/settings.py): update `clamp_speed()` bounds from `[0.5, 2.5]` to `[0.25, 3.0]`.
- [`src/kokoro_voice/controllers/menubar.py`](../../../../src/kokoro_voice/controllers/menubar.py):
  - Set `MIN_SPEED = 0.25` and `MAX_SPEED = 3.0`.
  - Set `SPEEDS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]`.
  - Keep `SPEED_STEP = 0.25` for `step_speed()` hotkey nudging.

## Acceptance Criteria
- [x] `clamp_speed()` accepts values in `[0.25, 3.0]` and clamps out-of-range values to `0.25` or `3.0`.
- [x] `menubar.MIN_SPEED == 0.25` and `menubar.MAX_SPEED == 3.0`.
- [x] `menubar.SPEEDS` includes `0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0`.
- [x] `step_speed()` steps cleanly by `0.25` and clamps at `0.25` and `3.0`.
- [x] Menu bar Speed submenu reflects the expanded range (or intentionally stays trimmed if decided during implementation).

## Tests
- Unit tests covering `clamp_speed` and `step_speed` at lower (`0.25`) and upper (`3.0`) bounds.
