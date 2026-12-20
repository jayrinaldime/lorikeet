# Expanded Playback Speed Range (0.25× – 3×)

- **Status:** Idea
- **Priority:** Medium

## Problem / Goal
Settings → General currently offers only five speed presets (`1×`, `1.25×`, `1.5×`, `1.75×`, `2×`) and clamps playback speed to `[0.5, 2.5]` in both the menubar controller and the backend settings model. There is no preset to slow down audio below `1×` (helpful for learning languages like Japanese) or go up to `2.5×`–`3×` for fast skimming.

## Proposal
Expand the speed bounds and preset list across the model, menubar controller, and Settings window:

1. **Speed bounds & presets**
   - Expand `MIN_SPEED` / `MAX_SPEED` from `[0.5, 2.5]` to `[0.25, 3.0]` in:
     - `src/kokoro_voice/controllers/menubar.py` (`MIN_SPEED`, `MAX_SPEED`, `SPEEDS`)
     - `src/kokoro_voice/models/settings.py` (`clamp_speed`)
   - Update `SPEEDS` to include slower and faster presets:
     `[0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]`.
   - Keep `SPEED_STEP = 0.25` for hotkey nudging via `step_speed()`.

2. **Settings → General UI (`src/kokoro_voice/views/settings_window.py`)**
   - The current single-row preset strip fits 5 buttons (`btn_w = 54`, `gap = 5`, `x = 150..440`).
   - Arrange the 10 presets cleanly (e.g., two rows of 5 buttons: `0.25×–1.25×` and `1.5×–3×`, adjusting vertical spacing for the controls below).
   - Slider automatically inherits `min_speed` / `max_speed`.

3. **Tests**
   - Update speed clamping/stepping assertions in `tests/test_settings_window.py`, `tests/test_speed_hotkeys.py`, and any server unit tests covering `clamp_speed` at the new boundaries (`0.25` and `3.0`).

## Open Questions
- **Audio quality at `0.25×` and `3×`:** Verify how Kokoro's `speed` parameter sounds at `0.25×` and `3×` (especially on Japanese `j` voices) — check whether artifacts appear at the extremes.
- **Menu bar submenu:** Should the menu bar's Speed submenu also show all 10 presets, or keep a shorter list while Settings shows the full set?
- **Per-language speed (optional follow-up):** Would a separate default speed override for Japanese/CJK (e.g., `0.75×` for `ja`, `1.25×` for `en`) be useful later?
