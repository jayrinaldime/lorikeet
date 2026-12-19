# Story 03.03: Wire Selection Hotkey into `menubar.py`

## Story
As a user, I want to press the selection hotkey from any app while Kokoro runs in the background and immediately hear the highlighted text read aloud.

## Scope / Technical Notes
- File: [`menubar.py`](../../../../menubar.py)
- Register `selection` hotkey (default `ctrl+opt+r`, configurable in `menubar.json`) via `HotkeyManager`.
- Run capture + `kokoro_client.call("speak", text=text, ...)` on a worker thread so the menu bar never stalls.
- Never activate or focus any Kokoro window.

## Acceptance Criteria
- [x] Pressing hotkey with highlighted text sends it to the `speak` socket command.
- [x] Pressing hotkey with nothing selected is a silent no-op.
- [x] Focused application never loses focus.
- [x] Can be silenced immediately with the Stop hotkey from Epic 02.

## Tests
- Manual cross-app smoke check.
