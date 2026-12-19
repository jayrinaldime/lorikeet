# Story 17.02: AppKit Recorder Panel & Hotkeys Submenu

## Story
As a user, I want to click a shortcut inside a **Hotkeys** submenu and simply press the new key combination—without typing strings or granting Accessibility permissions.

## Scope / Technical Notes
- Files: `menubar.py` (and optional `hotkey_recorder.py`; remember to update `deploy/install.sh` if added)
- Add a **Hotkeys** submenu listing each configurable action and its current glyph (e.g. `Stop speaking: ⌃⌥S`, `Mute: ⌃⌥M`).
- Show a small focused `NSPanel` displaying the target action name and instructions (*"Press a new shortcut… (Esc to cancel, Delete to clear)"*).
- Use `NSEvent.addLocalMonitorForEventsMatchingMask_handler_` so no Accessibility permission is required.
- Pause/unregister active Kokoro hotkeys while recording and always remove the local monitor on close.

## Acceptance Criteria
- [x] Clicking an item opens the focused recorder panel with no Accessibility prompt.
- [x] Pressing `Esc` cancels and restores previous hotkeys.
- [x] Pressing unmodified `Delete`/`Backspace` clears the binding.
- [x] Pressing a valid combo captures it and closes the panel cleanly.

## Tests
- Manual macOS UI smoke check across cancel, clear, and capture paths.
