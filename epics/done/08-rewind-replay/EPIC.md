# Epic 08: Rewind / Re-read Recent Speech

- **Status:** Done
- **Priority:** Medium
- **Phase:** 2
- **Roadmap:** [`roadmap/done/rewind-replay.md`](../../../roadmap/done/rewind-replay.md)
- **Dependencies:** None (pairs well with Epic 02 for a rewind hotkey)

## Goal
Let the user re-read/replay what was just said when they miss part of a reply, with a clean way to choose **how** to rewind (last reply, step back by chunk/sentence, skip back N seconds, or pick from recent history).

## Technical Design
- **`server.py`:** Maintain a bounded in-memory ring buffer `history = collections.deque(maxlen=10)` storing recent spoken items (`id`, `text`, `chunks`, `voice`, `speed`, `source`, `timestamp`).
- Add socket commands:
  - `history`: returns metadata + preview snippets of recent items.
  - `replay`: accepts optional `index` (default `0` = most recent), `mode` (`reply` | `chunk`), `steps`, and `interrupt` (`true`/`false`). Re-enqueues from stored text (zero extra disk bloat, respects current voice/speed).
  - *(Future enhancement if time-offset rewind is chosen: switch playback from `afplay` to `AVAudioPlayer`/`sounddevice` or keep recent wav files briefly.)*
- Expose **Replay last** + **Recent replies** submenu in [`menubar.py`](../../../menubar.py) and `kokoro replay [n]` / `kokoro history` in [`deploy/kokoro`](../../../deploy/kokoro).

## Open Decisions (Confirm Before Coding)
- Preferred default rewind style (last reply vs. chunk step-back vs. N-second jump vs. history picker).
- Interrupt current playback vs. append to queue.
- Play while muted or respect mute.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-bounded-history-buffer.md) | Add bounded recent-speech history buffer in `server.py` | `server.py` |
| [02](stories/02-replay-and-history-commands.md) | Add `history` and `replay` socket commands | `server.py` |
| [03](stories/03-menubar-and-cli-replay.md) | Add Replay last, Recent replies submenu, and `kokoro replay` | `menubar.py`, `deploy/kokoro` |

## Testing Plan
- **Automated (`pytest`):** Ring buffer caps at `maxlen`; `replay` re-enqueues most recent item; `replay` by index picks older item; empty history returns clean error/status.
- **Manual smoke checklist:** Listen to a reply, trigger Replay last → hears the same reply again cleanly.
