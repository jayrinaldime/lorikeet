# Speak Selected Text Hotkey

- **Status:** Done
- **Priority:** High

## Problem / Goal
Right now, Kokoro Voice only speaks Antigravity agent replies (or manual `kokoro say "..."` calls). If you're reading something in another app (browser, PDF viewer, Notes, editor, Slack, terminal), there is no quick way to highlight text and have it read aloud.

The goal is an **OS-level, system-wide hotkey** that works in **any application** as long as Kokoro is running in the background: grab whatever text is currently highlighted, send it to the local Kokoro TTS service, and never steal focus from the app you're using.

## Requirements
- **OS-level scope:** Must work globally across all macOS applications (browsers, PDFs, editors, terminals, chat apps, etc.) with no app-specific extensions required.
- **Background execution:** Only requires the Kokoro background service / menu bar app to be running; pressing the hotkey must not bring any window to the front or switch focus.
- **Non-destructive:** Does not leave the clipboard overwritten when using the copy-and-restore approach.

## Proposal
Reuse the global hotkey registration mechanism planned in [Global Hotkeys (Stop & Mute Toggle)](global-stop-hotkey.md) inside [`menubar.py`](../../menubar.py), and send the captured text to the existing `speak` command over `~/.kokoro-tts/kokoro.sock`.

How to capture the selected text on macOS:
1. **Simulate Copy + restore clipboard (most universal, recommended):**
   - Save the current clipboard contents (`NSPasteboard` / `pbpaste`).
   - Synthesize `Cmd+C` in the frontmost app (`CGEvent` / AppleScript `System Events`).
   - Wait briefly (~50–100 ms) for the clipboard change count to increment, read the copied text.
   - Restore the previous clipboard contents so you don't lose what you had copied.
   - *Note:* Requires macOS Accessibility permission to send `Cmd+C` via `CGEvent` / `System Events`.
2. **macOS Accessibility API (`AXUIElement`) alternative:** Read `AXSelectedText` from the focused UI element without touching the clipboard. Also requires Accessibility permission, and doesn't work uniformly in every app (some Electron/canvas apps/terminals ignore it).
3. **macOS Services / Quick Action (zero-permission fallback):** A Shortcut/Automator Quick Action that receives selected text and runs `kokoro say` via a global shortcut. Avoids Accessibility quirks in most native apps, though slower and harder to keep bundled.

## Expected Behavior
- Highlight any text in any app and press the hotkey → Kokoro queues and speaks the selected text.
- If nothing is selected (clipboard unchanged), do nothing silently.
- Preserves the user's previous clipboard contents when using the copy-and-restore approach.
- Uses the user's current voice and speed settings.
- Can be stopped/cleared immediately with the **Stop & Clear Queue** hotkey from [Global Hotkeys (Stop & Mute Toggle)](global-stop-hotkey.md).

## Relationship to Chrome Extension
This covers **Read Selection** across *all* macOS apps (including Chrome). If shipped first, the [Chrome Extension](../chrome-extension.md) mainly adds **Read Page / Article extraction** without needing a selection shortcut for Chrome only.

## Open Questions
- **Default shortcut:** Which key combination feels natural (e.g., `Ctrl+Opt+R` or `Ctrl+Opt+Space`)?
- **While muted:** Should an explicit "Speak Selection" hotkey pass `force: true` (speak even when Antigravity LLM replies are muted), or respect mute?
- **Interrupt vs. queue:** Should speaking selected text interrupt whatever is currently playing, or append to the queue?
- **Permission UX:** How should [`menubar.py`](../../menubar.py) notify the user if macOS Accessibility permission isn't granted yet?
