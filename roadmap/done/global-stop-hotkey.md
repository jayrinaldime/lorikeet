# Global Hotkeys (Stop & Mute Toggle)

- **Status:** Planned
- **Priority:** High

## Problem / Goal
When listening to TTS replies from the LLM, there is currently no quick keyboard way to control playback. Stopping speech, clearing the queue, or muting/unmuting requires clicking the menu bar icon or running `kokoro` commands in a terminal.

The goal is a set of **system-wide keyboard shortcuts** that work in **every application** (regardless of focus):
1. **Stop & Clear Queue:** Immediately stop the current speech and clear any queued replies (keeping TTS unmuted for future replies).
2. **Mute / Unmute Toggle:** Toggle mute on or off from anywhere. When muting, immediately stop playback, clear the queue, and reject incoming TTS requests (see [Mute Stops Immediately & Rejects Requests](pause-incoming-tts.md)).

## Proposal
The backend commands already exist over `~/.kokoro-tts/kokoro.sock`:
- `stop` — stops playback and clears the queue (same as `kokoro skip` in [`deploy/kokoro`](../deploy/kokoro) and **Stop speaking** in [`menubar.py`](../menubar.py)).
- `settings_set '{"muted": true|false}'` — toggles mute (paired with [Mute Stops Immediately & Rejects Requests](pause-incoming-tts.md) so muting also calls `clear_all()`).

Possible implementation approaches on macOS:
1. **Built into `menubar.py` (recommended):** Register both global hotkeys via Carbon `RegisterEventHotKey` (or `CGEventTap` / `pynput` / `NSEvent` global monitor) inside the existing menu bar app so no extra background process or third-party app is needed.
   - `RegisterEventHotKey` is preferred if available because it works globally without requiring macOS Accessibility permissions.
   - Store the configured shortcuts in `~/.kokoro-tts/menubar.json` (or `~/.kokoro-tts/settings.json`) and display them next to **Stop speaking** and **Mute** in the menu bar.
2. **macOS Shortcuts / Quick Action (lightweight alternative):** Create Shortcuts running `kokoro skip` and toggling `kokoro mute`/`kokoro unmute`, then bind global keyboard shortcuts in System Settings. Zero code changes, though harder to distribute and keep in sync with the menu bar UI.

## Expected Behavior
- **Stop & Clear hotkey:** Pressing it from any focused app immediately calls the socket `stop` command. Stops current audio and clears the pending queue. Leaves mute state unchanged.
- **Mute / Unmute hotkey:** Pressing it from any focused app toggles `muted` (and updates the menu bar icon immediately). When toggling **on**, it immediately stops playback and clears the queue as well.
- Both work with no focus stealing or window popping up.
- If the service is stopped or nothing is playing, they are harmless no-ops.
- Optional: show a brief visual cue (menu bar icon state already covers mute/unmute).

## Open Questions
- **Default shortcuts:** Which key combinations feel natural and avoid conflicting with common macOS / IDE / browser shortcuts (e.g., `Ctrl+Opt+S` for Stop and `Ctrl+Opt+M` for Mute toggle)?
- **Customizability:** Should the hotkeys be configurable from the menu bar UI, or just via config file?
