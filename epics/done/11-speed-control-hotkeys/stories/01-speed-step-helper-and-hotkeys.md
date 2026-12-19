# Story 11.01: Speed Step Helper & Global Hotkey Bindings

## Story
As a user, I want global shortcuts to nudge speech speed up or down without opening the menu bar.

## Scope / Technical Notes
- File: [`menubar.py`](../../../../menubar.py)
- Add `step_speed(current, delta, min_s=0.5, max_s=2.5)`.
- Register optional `speed_up` / `speed_down` hotkeys via `HotkeyManager`.

## Acceptance Criteria
- [x] Clamps speed cleanly to `[0.5, 2.5]` with floating-point rounding (e.g., `1.25`, `1.5`).
- [x] Updates menu bar state immediately and persists via `settings_set`.

## Tests
- Unit test for `step_speed` edge cases.
