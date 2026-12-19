# Epic 03: Speak Selected Text Hotkey (OS-Level)

- **Status:** Done
- **Priority:** High
- **Phase:** 1
- **Roadmap:** [`roadmap/done/speak-selection-hotkey.md`](../../../roadmap/done/speak-selection-hotkey.md)
- **Dependencies:** [Epic 02: Global Hotkeys](../02-global-hotkeys/EPIC.md)

## Goal
Provide an **OS-level, background-only hotkey** that captures whatever text is currently highlighted in **any macOS application** (browser, PDF, editor, Notes, terminal, Slack, etc.) and immediately sends it to Kokoro TTS without stealing focus or overwriting the user's clipboard.

## Technical Design
- Reuse `HotkeyManager` from Epic 02 inside [`menubar.py`](../../../menubar.py) (default shortcut e.g. `ctrl+opt+r`, configurable in `~/.kokoro-tts/menubar.json`).
- Create a small capture helper (e.g., `selection.py`):
  1. Snapshot current pasteboard (`NSPasteboard.generalPasteboard()` — save string/changeCount, ideally preserving pasteboard items if non-text).
  2. Post a synthetic `Cmd+C` (`CGEventCreateKeyboardEvent` with `kCGEventFlagMaskCommand`) to the frontmost app.
  3. Poll `changeCount` briefly (e.g., up to 200 ms in 15 ms steps).
  4. If unchanged → nothing was selected, return `""` silently.
  5. If changed → read the copied plain text, restore the saved clipboard contents, and return the text.
- Send non-empty text to `kokoro_client.call("speak", text=text, ...)` over `~/.kokoro-tts/kokoro.sock`.
- **Accessibility permission check:** Check `AXIsProcessTrusted()` before posting `CGEvent`; if not trusted, log a clear message and show a one-time non-intrusive macOS notification / menu bar status note explaining how to enable Accessibility permission for the menu bar app.

## Decisions Confirmed
- Passes `force: true` so speaking highlighted text works even while LLM replies are muted.
- Interrupt vs. queue is a configurable setting (`selection_interrupt` in `~/.kokoro-tts/menubar.json`, toggled via **Interrupt playback for selection** in the menu bar; defaults to `true`).

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-clipboard-copy-and-restore-helper.md) | Implement save-clipboard → `Cmd+C` → restore helper | `selection.py` |
| [02](stories/02-accessibility-permission-check.md) | Detect missing Accessibility permission cleanly | `selection.py`, `menubar.py` |
| [03](stories/03-wire-selection-hotkey-in-menubar.md) | Register hotkey and send selection to `speak` | `menubar.py` |
| [04](stories/04-selection-tests-and-smoke.md) | Unit tests (mocked pasteboard/events) + cross-app smoke | `tests/` |

## Testing Plan
- **Automated (`pytest`):**
  - Mocked pasteboard & `Cmd+C` emitter: text captured and original clipboard restored.
  - Mocked pasteboard unchanged: returns `""` and does not send a `speak` request.
  - Missing Accessibility permission returns gracefully without crashing.
- **Manual smoke checklist:**
  - Highlight text in Chrome, Preview (PDF), VS Code/editor, and Notes → press hotkey → speaks highlighted text and previous clipboard is intact.
  - Press hotkey with nothing highlighted → silent no-op.
