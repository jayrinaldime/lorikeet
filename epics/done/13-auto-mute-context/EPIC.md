# Epic 13: Auto-Mute (Calls, Focus & Lock Screen)

- **Status:** Done
- **Priority:** Low
- **Phase:** 3
- **Roadmap:** [`roadmap/auto-mute-context.md`](../../../roadmap/done/auto-mute-context.md)
- **Dependencies:** [Epic 01: Mute Stops Immediately](../01-mute-stops-immediately/EPIC.md)

## Goal
Automatically suppress TTS during awkward moments—screen lock, active calls/mic, or macOS Focus/Do Not Disturb—without overwriting your manual mute preference.

## Technical Design
- Keep a separate runtime `auto_muted_reasons` set (never mutating the saved `muted` flag in `settings.json`).
- Effective mute = `manual_muted or bool(auto_muted_reasons)`.
- Implement independent, toggleable watchers inside [`menubar.py`](../../../menubar.py) (or a small `context_mute.py` helper):
  1. Screen lock/unlock via `NSDistributedNotificationCenter` (`com.apple.screenIsLocked` / `screenIsUnlocked`).
  2. Active microphone detection (CoreAudio / macOS input device running check).
  3. Focus / Do Not Disturb check where supported without brittle private APIs.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-screen-lock-auto-mute.md) | Auto-mute on macOS screen lock/unlock | `context_mute.py`, `menubar.py` |
| [02](stories/02-active-mic-auto-mute.md) | Auto-mute when microphone is active (calls) | `context_mute.py` |
| [03](stories/03-focus-mode-auto-mute.md) | Investigate and add Focus / DND auto-mute toggle | `context_mute.py` |

## Testing Plan
- **Automated (`pytest`):** Verify effective mute state logic (`manual_muted` is never cleared when auto-mute reason clears).
- **Manual smoke checklist:** Lock screen → playback stops and stays muted; unlock → resumes only if not manually muted.
