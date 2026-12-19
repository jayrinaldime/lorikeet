# Speed Up / Slow Down Hotkeys

- **Status:** Idea
- **Priority:** Low

## Problem / Goal
Changing playback speed currently requires clicking the menu bar icon or running `kokoro speed <n>` in a terminal. When skimming a long passage or slowing down for dense material, a quick keypress is much faster.

## Proposal
- Reuse the global hotkey infrastructure from [Global Hotkeys (Stop & Mute Toggle)](global-stop-hotkey.md) in [`menubar.py`](../menubar.py).
- Add two optional shortcuts to step speed by `±0.25×` (clamped to `0.5–2.5×`, persisted via `settings_set`).
- Reflect the new speed immediately in the menu bar and apply it to the next queued chunk (no service restart needed).

## Open Questions
- Default step size (`0.25×` vs. `0.15×`)?
- Should a speed change show a subtle feedback cue (e.g. menu bar title flash) or stay silent?
