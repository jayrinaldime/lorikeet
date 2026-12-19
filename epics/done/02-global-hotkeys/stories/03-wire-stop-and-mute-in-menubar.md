# Story 02.03: Wire Stop & Mute Hotkeys into `menubar.py`

## Story
As a user, I want to press the Stop hotkey to silence/clear playback and the Mute hotkey to toggle mute from any app, and see the shortcuts listed in the menu bar.

## Scope / Technical Notes
- File: [`menubar.py`](../../../../menubar.py)
- Instantiate `HotkeyManager` in `KokoroBar.__init__`.
- Bind `stop` → `self.post("stop")` and `mute` → `self.toggle_mute(None)`.
- Display shortcut hint text in menu item labels (e.g., `Stop speaking (⌃⌥S)` / `Mute (⌃⌥M)`).
- Call `unregister_all()` on quit.

## Acceptance Criteria
- [x] Stop hotkey immediately stops audio and clears the queue without changing mute state.
- [x] Mute hotkey toggles mute, stops audio immediately when muting, and updates the menu bar icon immediately.
- [x] Shortcuts appear in the menu bar labels.
- [x] Quitting the menu bar app cleanly unregisters both hotkeys.

## Tests
- Manual cross-app smoke check.
