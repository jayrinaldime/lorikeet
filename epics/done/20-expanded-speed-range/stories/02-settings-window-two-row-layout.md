# Story 20.02: Update Settings → General Preset Button Layout

## Story
As a user, I want all 10 speed preset buttons displayed neatly in Settings → General without clipping or overlapping other controls.

## Scope / Technical Notes
- [`src/kokoro_voice/views/settings_window.py`](../../../../src/kokoro_voice/views/settings_window.py):
  - The current single-row strip (`btn_w = 54`, `gap = 5`, `x = 150`) only fits 5 buttons before reaching `x = 440`.
  - Wrap `self._speeds` into rows of 5 (e.g., Row 1: `0.25×`, `0.5×`, `0.75×`, `1×`, `1.25×`; Row 2: `1.5×`, `1.75×`, `2×`, `2.5×`, `3×`).
  - Adjust vertical spacing for controls placed below the speed presets (such as CJK text mode / remaining General tab rows) so nothing overlaps.
  - Keep `self._speed_slider` bound to `self._min_speed` / `self._max_speed` and `format_speed_label()`.

## Acceptance Criteria
- [x] All 10 speed preset buttons render inside the Settings → General tab width without clipping.
- [x] No vertical overlap with controls above or below the speed section.
- [x] Clicking any preset calls `on_set_speed` with the matching float and highlights only the active button.
- [x] Moving the slider spans `0.25×` to `3×` and updates the readout label (`0.25×`, `0.5×`, `0.75×`, …, `3×`).

## Tests
- Unit tests in `tests/test_settings_window.py` verifying label formatting and min/max clamping with the new bounds.
