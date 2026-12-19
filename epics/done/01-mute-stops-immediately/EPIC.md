# Epic 01: Mute Stops Immediately & Rejects Requests

- **Status:** Done
- **Priority:** High
- **Phase:** 1
- **Roadmap:** [`roadmap/done/pause-incoming-tts.md`](../../../roadmap/done/pause-incoming-tts.md)
- **Dependencies:** None

## Goal
Upgrade the existing **Mute** toggle so that muting immediately stops whatever is currently playing, wipes the pending queue, prevents `speak_hook.py` from wasting work parsing transcripts, and keeps rejecting incoming TTS requests while keeping the Kokoro model warm for instant unmute.

## Technical Design
- **`server.py` (`cmd_settings_set`):** When `args.get("muted") is True`, immediately call `clear_all()` after updating `s["muted"] = True` and saving settings (no-op if nothing is playing).
- **`server.py` (`cmd_reply` / `cmd_speak`):** Keep existing mute check (`if s["muted"] ...`). Decide whether `force: true` on `cmd_speak` should still be honored or rejected (default: keep `force` available for explicit manual actions unless changed later).
- **`speak_hook.py` (`main`):** Read `~/.kokoro-tts/settings.json` directly before reading `transcriptPath` or connecting to the socket. If `muted` is `true`, exit silently immediately. Any missing/corrupt settings file defaults to `muted: false` so the hook never breaks.
- **`menubar.py`:** Confirm `toggle_mute()` updates the menu item label and SF Symbol icon state immediately (not waiting up to 3 s for the next poll tick).

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-clear-queue-on-mute.md) | Immediately stop playback and clear queue on mute | `server.py` |
| [02](stories/02-hook-early-exit-when-muted.md) | Exit early in `speak_hook.py` when muted | `speak_hook.py` |
| [03](stories/03-menubar-instant-mute-feedback.md) | Update menu bar icon immediately on mute toggle | `menubar.py` |
| [04](stories/04-mute-unit-and-socket-tests.md) | Add automated tests for immediate mute behavior | `tests/` |

## Testing Plan
- **Automated (`pytest`):**
  - `settings_set {"muted": true}` invokes `clear_all()` and persists `muted: true`.
  - `settings_set {"muted": true}` when queue is empty succeeds cleanly (no-op).
  - `reply` while muted returns `{"status": "muted"}` and does not call `enqueue()`.
  - `speak_hook.py` exits before opening `transcriptPath` or calling `kokoro_client.call()` when `muted: true`.
- **Manual smoke checklist:**
  - Trigger a long reply, click **Mute** → audio stops immediately and stays silent.
  - Send another turn while muted → no speech.
  - Click **Unmute** → next reply speaks immediately with no model reload delay.
