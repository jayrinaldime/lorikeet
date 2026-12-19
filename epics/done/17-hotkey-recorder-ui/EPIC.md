# Epic 17: Menu Bar Hotkey Recorder UI

- **Status:** Done
- **Priority:** Medium
- **Phase:** 2
- **Roadmap:** [`roadmap/done/hotkey-recorder-ui.md`](../../../roadmap/done/hotkey-recorder-ui.md)
- **Dependencies:** [Epic 02: Global Hotkeys (Stop & Mute Toggle)](../02-global-hotkeys/EPIC.md)

## Goal
Let users change any registered global hotkey directly from the menu bar—click an item (e.g., **Hotkeys → Mute: ⌃⌥M**), press the desired key combination, and apply it immediately with no manual JSON editing, no restart, and no Accessibility permissions.

## Technical Design
- Add a helper in [`hotkeys.py`](../../../hotkeys.py) (or a small companion `hotkey_recorder.py` module—update `deploy/install.sh` if a new module is added):
  - `combo_from_keycode(keycode: int, modifier_flags: int) -> str | None` (reverse map of `KEY_CODES` + `NSEventModifierFlag*` → `"ctrl+opt+m"`).
  - `save_hotkey(name: str, combo: str, path=DEFAULT_PREFS_PATH)` that updates only `data["hotkeys"][name]` while preserving `icon` and all other keys in `~/.kokoro-tts/menubar.json`.
- Add a lightweight AppKit recorder panel (`NSPanel` + `NSEvent.addLocalMonitorForEventsMatchingMask_handler_`):
  - Only listens inside our own focused window → **zero Accessibility permission required**.
  - Temporarily unregisters Kokoro's active hotkeys while the panel is open so pressing an existing shortcut doesn't trigger Stop/Mute while recording.
  - Handles `Esc` to cancel (restoring previous hotkeys) and unmodified `Delete`/`Backspace` to clear/unbind the shortcut.
  - Ignores modifier-only key presses and requires at least one modifier for non-function keys (matching `parse_hotkey()`).
- In [`menubar.py`](../../../menubar.py):
  - Add a **Hotkeys** submenu populated dynamically from registered actions (`Stop speaking`, `Mute`, and future Epics 03, 06, 11).
  - On capture, re-register live via `HotkeyManager.register()`, persist via `save_hotkey()`, and refresh both the submenu title and the main menu item hint (`Stop speaking (⌃⌥S)`, `Mute (⌃⌥M)`).
  - On registration conflict (non-zero OSStatus), restore the previous binding and surface a brief warning.
  - Optionally add **Reset to defaults** at the bottom of the submenu.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-nsevent-to-combo-and-config-save.md) | Reverse keycode/modifier formatter & `save_hotkey()` config helper | `hotkeys.py` |
| [02](stories/02-recorder-panel-in-menubar.md) | AppKit hotkey recorder panel & **Hotkeys** submenu | `hotkey_recorder.py` / `menubar.py` |
| [03](stories/03-live-reregister-and-tests.md) | Live re-registration, conflict rollback, unit tests & smoke check | `menubar.py`, `tests/` |

## Testing Plan
- **Automated (`pytest`):**
  - Reverse-mapping `(keycode, modifier_flags)` back to canonical shortcut strings (`ctrl+opt+s`, `cmd+shift+m`, `f5`).
  - Rejecting modifier-only events and non-F-key presses without modifiers.
  - `save_hotkey()` preserves `icon` and sibling `hotkeys` entries, and creates `menubar.json` if missing.
  - Live conflict rollback restores the previous binding in `HotkeyManager`.
- **Manual smoke checklist:**
  - Click **Hotkeys → Mute**, press a new combo (e.g. `⌘⇧M`) → menu labels update immediately, `menubar.json` updates, and `⌘⇧M` toggles mute from another app without restarting.
  - Press `Esc` while recording → cancels and keeps previous shortcut working.
  - Press unmodified `Delete` → clears/unbinds the shortcut and removes its hint from the menu label.
  - Try binding a shortcut already claimed by another app → warns and keeps previous binding.
