# Mute Stops Immediately & Rejects Requests

- **Status:** Done
- **Priority:** High

## Problem / Goal
Sometimes you want the LLM and the Kokoro service to keep running, but you do not want to hear any TTS updates at all — even while the LLM keeps sending progress updates.

Instead of adding a separate "Pause" toggle, the decision is to **upgrade the existing Mute feature**: clicking **Mute** (or running `kokoro mute`) should **immediately stop any current speech and clear the queue**, regardless of whether something is currently playing, and keep rejecting new TTS requests until unmuted.

## Current Behavior (Gap Analysis)
- In [`server.py`](../../server.py), setting `muted: true` already skips queueing new `reply` and `speak` requests (returning `{"status": "muted"}`), unless `force: true` is passed on `speak`.
- **Gaps compared to the goal:**
  1. Turning on `muted` in `cmd_settings_set` does **not** call `clear_all()`, so anything already speaking or queued continues to play.
  2. [`speak_hook.py`](../../speak_hook.py) still parses the transcript and sends the full reply over the Unix socket on every turn instead of exiting early when paused/muted.
  3. `cmd_speak` accepts a `force: true` override that bypasses `muted`.
  4. There is no distinct "stop processing / paused" state in the UI/CLI (or a global hotkey to toggle it alongside [Global Stop & Clear Queue Hotkey](global-stop-hotkey.md)).

## Proposal
1. **Immediate silence on mute:** When `muted` is set to `true` in `cmd_settings_set` ([`server.py`](../../server.py)), immediately call `clear_all()` so current audio stops and the queue is wiped right away (no-op if nothing is playing). This covers the menu bar **Mute** button, `kokoro mute`, and any socket client.
2. **Short-circuit in `speak_hook.py`:** Read `~/.kokoro-tts/settings.json` directly in [`speak_hook.py`](../../speak_hook.py) before parsing the transcript or calling the socket, and exit immediately when `muted` is `true`.
3. **Keep service warm:** Keep the background service running and the model loaded so unmuting resumes instantly.
4. **Menu bar UX:** Confirm [`menubar.py`](../../menubar.py) reflects the muted icon state immediately when toggled, and expose a global mute/unmute hotkey (tracked in [Global Hotkeys (Stop & Mute Toggle)](../global-stop-hotkey.md)).

## Open Questions
- Should `cmd_speak` with `force: true` still bypass `muted`, or should mute block every TTS request without exception?
- Should mute state continue persisting across restarts (as `settings.json` does today)?
