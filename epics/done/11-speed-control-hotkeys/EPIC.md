# Epic 11: Speed Up / Slow Down Hotkeys

- **Status:** Done
- **Priority:** Low
- **Phase:** 3
- **Roadmap:** [`roadmap/speed-control-hotkeys.md`](../../../roadmap/done/speed-control-hotkeys.md)
- **Dependencies:** [Epic 02: Global Hotkeys](../02-global-hotkeys/EPIC.md)

## Goal
Nudge playback speed up or down (`±0.25×`, clamped to `0.5–2.5×`) from any app with a keypress.

## Technical Design
- Reuse `HotkeyManager` from Epic 02 in [`menubar.py`](../../../menubar.py) (configurable keys in `menubar.json`, step size `0.25` by default).
- Call `settings_set {"speed": clamped}` and refresh menu bar checkmark immediately.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-speed-step-helper-and-hotkeys.md) | Add speed step clamping helper and bind hotkeys | `menubar.py`, `tests/` |

## Testing Plan
- **Automated (`pytest`):** Step math clamps cleanly at `0.5` and `2.5`.
- **Manual smoke checklist:** Press speed-up / speed-down hotkeys from another app and verify next chunk reflects the new speed.
