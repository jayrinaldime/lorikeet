# Epic 07: True Pause / Resume

- **Status:** Done
- **Priority:** Medium
- **Phase:** 2
- **Roadmap:** [`roadmap/done/pause-resume.md`](../../../roadmap/done/pause-resume.md)
- **Dependencies:** None

## Goal
Freeze active playback and pick up right where you left off **without wiping the queue** (distinct from **Stop**, which clears everything, and **Mute**, which blocks incoming requests).

## Technical Design
- **`server.py`:** Track a `paused` state protected by `play_lock` and a `pause_event` (`threading.Event`).
  - `pause`: set `paused = True`, clear `pause_event`, send `SIGSTOP` to `current_player` if running.
  - `resume`: set `paused = False`, set `pause_event`, send `SIGCONT` to `current_player` if running.
  - `toggle_pause`: flip state.
  - Ensure `clear_all()` / `stop_playback()` sends `SIGCONT` (or `terminate()`/`kill()`) before waiting on a stopped process so nothing deadlocks.
  - `player_loop()` waits on `pause_event` before starting the next chunk.
- Expose in [`deploy/kokoro`](../../../deploy/kokoro) (`pause`, `resume`) and [`menubar.py`](../../../menubar.py) (**Pause / Resume** menu item, optional hotkey via Epic 02).

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-server-pause-resume-signals.md) | Add `pause`, `resume`, `toggle_pause` in `server.py` | `server.py` |
| [02](stories/02-menubar-and-cli-pause-resume.md) | Expose Pause / Resume in menu bar and `kokoro` CLI | `menubar.py`, `deploy/kokoro` |

## Testing Plan
- **Automated (`pytest`):** Mocked player receives `SIGSTOP`/`SIGCONT`; `stop` while paused cleanly terminates without hanging; `player_loop` does not start next chunk while paused.
- **Manual smoke checklist:** Pause mid-sentence, wait 5 seconds, resume → continues cleanly from the same spot and plays remaining queued chunks.
