# Epic 05: Hook & Queue Improvements

- **Status:** Done
- **Priority:** Medium
- **Phase:** 2
- **Roadmap:** [`roadmap/done/hook-and-queue-improvements.md`](../../../roadmap/done/hook-and-queue-improvements.md)
- **Dependencies:** [Epic 01: Mute Stops Immediately](../01-mute-stops-immediately/EPIC.md)

## Goal
Reduce unnecessary LLM chatter and polish queue visibility:
- Skip subagent turns and de-duplicate identical replies in `speak_hook.py`.
- Add a backlog-only skip command (drop queued chunks while letting the current sentence finish).
- Improve queue depth visibility in the menu bar and sync docs.

## Technical Design
- **`speak_hook.py`:** Filter out subagent transcript paths/turns if distinguishable in the hook payload, and store the SHA-256 hash of the last spoken reply (e.g., `~/.kokoro-tts/last_reply_hash`) to drop duplicate consecutive triggers.
- **`server.py`:** Add `skip_backlog` (or `clear_queue`) socket command that clears `pending` and `audio_q` *without* calling `stop_playback()` and increments `epoch` carefully so the currently playing chunk finishes cleanly while queued ones are dropped.
- **`menubar.py`:** Add a compact queue depth indicator (e.g., menu bar title/tooltip or badge) when queued > 0, and add a **Skip queued** menu item.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-skip-subagent-and-dedup.md) | Skip subagent turns and deduplicate identical replies | `speak_hook.py` |
| [02](stories/02-backlog-only-skip.md) | Add backlog-only skip command (keep current sentence) | `server.py`, `deploy/kokoro` |
| [03](stories/03-menubar-queue-badge.md) | Show queue depth badge and Skip queued item in menu bar | `menubar.py` |

## Testing Plan
- **Automated (`pytest`):** Duplicate reply hash skipped; new reply passes through; `skip_backlog` clears pending/ready while leaving `current_player` running.
- **Manual smoke checklist:** Queue 3 replies, trigger Skip queued → current sentence finishes, remaining 2 are silent.
