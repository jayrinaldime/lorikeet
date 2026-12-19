# Menu Bar Hotkey Recorder UI

- **Status:** Planned
- **Priority:** Medium
- **Phase:** 2

## Problem / Goal
Global hotkeys (Epic 02) currently require manually editing `~/.kokoro-tts/menubar.json` and restarting the menu bar app. Users should be able to rebind any hotkey straight from the menu bar by clicking it and pressing the key combination they want—no typing shortcut strings and no restart.

## Proposal
- Add a **Hotkeys** submenu in `menubar.py` listing every registered action and its current shortcut (e.g., `Stop speaking: ⌃⌥S`, `Mute: ⌃⌥M`, plus any future hotkeys added by Epics 03, 06, and 11).
- Clicking an item opens a small, focused AppKit `NSPanel` / `NSWindow` (*"Press a new shortcut for Mute… (Esc to cancel, Delete to clear)"*).
- Capture the next keystroke using `NSEvent.addLocalMonitorForEventsMatchingMask_handler_`—because it only monitors our own focused panel, **no macOS Accessibility permissions** are required.
- Temporarily pause/unregister existing Kokoro hotkeys while recording so pressing a current binding doesn't fire its action mid-record.
- Convert `(keyCode, modifierFlags)` into our existing shortcut string format (e.g. `ctrl+opt+m`), validate/re-register live via `HotkeyManager`, save to `~/.kokoro-tts/menubar.json` (preserving `icon` and other keys), and update menu labels immediately.
- If the new combo conflicts with another app or is invalid, show a brief message and restore the previous binding.
- Handle `Esc` (cancel, restore previous) and unmodified `Delete`/`Backspace` (clear/unbind).

## Open Questions
- Should we also add a **"Reset to defaults"** item at the bottom of the **Hotkeys** submenu?
