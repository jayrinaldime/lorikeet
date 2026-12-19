# Epic 06: Speak Clipboard Hotkey

- **Status:** Done
- **Priority:** Medium
- **Phase:** 2
- **Roadmap:** [`roadmap/done/speak-clipboard-hotkey.md`](../../../roadmap/done/speak-clipboard-hotkey.md)
- **Dependencies:** [Epic 02: Global Hotkeys](../02-global-hotkeys/EPIC.md)

## Goal
Provide a **zero-permission** sibling hotkey (no `Cmd+C` simulation, no Accessibility permission required) that speaks whatever plain text is currently on your clipboard, plus a CLI option `kokoro say --clipboard`.

## Technical Design
- Reuse `HotkeyManager` from Epic 02 inside [`menubar.py`](../../../menubar.py) (default shortcut e.g. `ctrl+opt+v`, configurable in `menubar.json`).
- Read plain text from `NSPasteboard.generalPasteboard().stringForType_(NSPasteboardTypeString)` (or `pbpaste` in CLI).
- If empty or non-text (image/file), do nothing silently.
- Send text to `kokoro_client.call("speak", text=text, ...)` over the Unix socket.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-read-clipboard-and-wire-hotkey.md) | Read plain-text clipboard and register global hotkey | `menubar.py` |
| [02](stories/02-cli-say-clipboard.md) | Add `kokoro say --clipboard` (or `kokoro paste`) | `deploy/kokoro` |

## Testing Plan
- **Automated (`pytest`):** Empty/non-text clipboard ignored; valid text sent to `speak`.
- **Manual smoke checklist:** Copy a paragraph in any app, press hotkey → spoken aloud without touching Accessibility settings.
