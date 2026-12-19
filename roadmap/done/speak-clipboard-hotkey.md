# Speak Clipboard Hotkey

- **Status:** Done
- **Priority:** Medium

## Problem / Goal
The [Speak Selected Text Hotkey](speak-selection-hotkey.md) requires simulating `Cmd+C` (which needs macOS Accessibility permission). A sibling shortcut that reads whatever is **already on the clipboard** works instantly with zero Accessibility permissions and pairs well with normal copy workflows.

## Proposal
- Register a global hotkey in [`menubar.py`](../../menubar.py) using Carbon `RegisterEventHotKey` (same mechanism as [Global Hotkeys (Stop & Mute Toggle)](global-stop-hotkey.md), no Accessibility permission required).
- Read the current plain-text clipboard via `NSPasteboard` (or `pbpaste`) and send it to `speak` over `~/.kokoro-tts/kokoro.sock`.
- If the clipboard is empty or non-text (e.g., an image), do nothing silently.
- Also works nicely as a CLI command (`kokoro say --clipboard` or `kokoro paste`).

## Open Questions
- Default shortcut?
- Should it pass `force: true` when muted, or respect the global mute switch?
- Should it interrupt current speech or append to the queue?
