# Hook & Queue Improvements

- **Status:** Planned
- **Priority:** Medium

Unimplemented small items carried over from [`docs/PLAN.md`](../docs/PLAN.md).

## Items
1. **Skip backlog only (keep current sentence):** Add a socket command / menu bar option that drops queued chunks while letting the currently playing sentence finish (distinct from `stop`, which cuts off playback immediately).
2. **Hook filtering & deduplication:** In [`speak_hook.py`](../speak_hook.py), skip subagent turns and de-duplicate identical replies.
3. **Menu bar queue depth badge:** Consider showing queue depth as a badge in [`menubar.py`](../menubar.py) (status line already shows `"speaking (n queued)"`).
4. **Docs sync:** Update `docs/` and [`README.md`](../README.md) as each item ships.
