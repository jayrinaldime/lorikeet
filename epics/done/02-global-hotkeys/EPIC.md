# Epic 02: Global Hotkeys (Stop & Mute Toggle)

- **Status:** Done
- **Priority:** High
- **Phase:** 1
- **Roadmap:** [`roadmap/done/global-stop-hotkey.md`](../../../roadmap/done/global-stop-hotkey.md)
- **Dependencies:** [Epic 01: Mute Stops Immediately](../01-mute-stops-immediately/EPIC.md)

## Goal
Provide **system-wide keyboard shortcuts** that work in **every macOS application** (regardless of focus) to:
1. **Stop & Clear Queue** — immediately cut off speech and wipe pending audio (leaving mute state unchanged).
2. **Mute / Unmute Toggle** — toggle mute on/off from anywhere (stopping immediately when muting via Epic 01).

## Technical Design
- Add a small reusable hotkey helper module (e.g., `hotkeys.py`) using macOS Carbon `RegisterEventHotKey` via `ctypes` (or PyObjC if already installed).
  - Why Carbon `RegisterEventHotKey`: works globally across all apps **without requiring macOS Accessibility permissions**, zero extra background processes, and zero focus stealing.
- Integrate into [`menubar.py`](../../../menubar.py) so hotkeys run inside the existing `com.user.kokoro-menubar` app lifecycle (and clean up on quit).
- Persist hotkey definitions in `~/.kokoro-tts/menubar.json` (e.g. `hotkeys: {"stop": "ctrl+opt+s", "mute": "ctrl+opt+m"}`) with safe defaults and a parser that supports `cmd`, `ctrl`, `opt`/`alt`, `shift` + key name.
- Dispatch hotkey callbacks on a background thread (or safely back to the menu bar main thread) to call `kokoro_client.call("stop")` or toggle `settings_set {"muted": ...}` so the Cocoa event loop never blocks.
- Display the active shortcut hints next to **Stop speaking** and **Mute** in the menu bar.
- Gracefully handle registration conflicts (log a warning and skip the conflicting binding without crashing `menubar.py`).

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-hotkey-parser-and-config.md) | Hotkey string parser & config schema in `menubar.json` | `hotkeys.py` |
| [02](stories/02-carbon-hotkey-registration.md) | Register/unregister global hotkeys via `RegisterEventHotKey` | `hotkeys.py` |
| [03](stories/03-wire-stop-and-mute-in-menubar.md) | Wire Stop & Mute hotkeys into `menubar.py` with menu hints | `menubar.py` |
| [04](stories/04-hotkey-tests-and-smoke.md) | Unit tests for parser/config + manual cross-app smoke check | `tests/` |

## Testing Plan
- **Automated (`pytest`):**
  - Parse valid shortcut strings (`ctrl+opt+s`, `cmd+shift+k`, case-insensitive, modifier aliases `alt`/`option`).
  - Reject invalid/malformed shortcut strings gracefully.
  - Config load falls back to defaults when `menubar.json` is missing or omits `hotkeys`.
- **Manual smoke checklist:**
  - Press Stop hotkey while focused in Chrome, Finder, and Antigravity → audio stops and queue clears immediately.
  - Press Mute hotkey from another app → stops immediately and menu bar icon switches to muted; press again → unmutes and icon restores.
  - Press either hotkey while idle or with the service stopped → harmless no-op.
