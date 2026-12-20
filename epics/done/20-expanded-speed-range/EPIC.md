# Epic 20: Expanded Playback Speed Range (0.25× – 3×)

- **Status:** Done
- **Priority:** Medium
- **Phase:** 2
- **Roadmap:** [`roadmap/done/expanded-speed-range.md`](../../../roadmap/done/expanded-speed-range.md)
- **Dependencies:** [Epic 11: Speed Up / Slow Down Hotkeys](../11-speed-control-hotkeys/EPIC.md)

## Goal
Expand playback speed presets and clamping bounds from `[0.5, 2.5]` (`1×–2×`) to `[0.25, 3.0]` (`0.25×, 0.5×, 0.75×, 1×, 1.25×, 1.5×, 1.75×, 2×, 2.5×, 3×`) so users can slow down audio for language learning (e.g., Japanese) or speed it up to `2.5×–3×` for fast skimming.

## Technical Design
- **Model & Controller bounds:**
  - Update `MIN_SPEED = 0.25`, `MAX_SPEED = 3.0`, and `SPEEDS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]` in [`src/kokoro_voice/controllers/menubar.py`](../../../src/kokoro_voice/controllers/menubar.py).
  - Update `clamp_speed()` in [`src/kokoro_voice/models/settings.py`](../../../src/kokoro_voice/models/settings.py) to clamp to `[0.25, 3.0]` (ideally sharing constants or keeping both in sync).
  - Keep `SPEED_STEP = 0.25` for hotkey nudging via `step_speed()`.
- **Settings → General UI:**
  - Update [`src/kokoro_voice/views/settings_window.py`](../../../src/kokoro_voice/views/settings_window.py) to lay out the 10 preset buttons in two clean rows of 5 (`0.25×–1.25×` and `1.5×–3×`) since the current single row only fits 5 buttons (`x = 150..440`).
  - Adjust vertical positioning of controls below the speed buttons so nothing overlaps.
  - The slider automatically inherits `min_speed` / `max_speed`.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-expand-speed-bounds-and-presets.md) | Expand speed bounds and preset list | `src/kokoro_voice/models/settings.py`, `src/kokoro_voice/controllers/menubar.py` |
| [02](stories/02-settings-window-two-row-layout.md) | Update Settings → General preset button layout | `src/kokoro_voice/views/settings_window.py` |
| [03](stories/03-tests-and-audio-check.md) | Update unit tests and document manual verification | `tests/` |

## Testing Plan
- **Automated (`pytest`):** Verify `clamp_speed`, `step_speed`, and Settings state clamping at `0.25` and `3.0`, plus formatting of all 10 labels.
- **Manual smoke checklist:** Open Settings → General on macOS, confirm two-row speed buttons don't overlap neighboring controls, test `0.25×`/`0.5×`/`0.75×` on Japanese speech and `2.5×`/`3×` on English speech, and verify hotkeys clamp at `0.25×` and `3×`.
