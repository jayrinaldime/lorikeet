# Tests & Hardening

- **Status:** Planned
- **Priority:** Medium

Unimplemented testing and hardening items carried over from [`docs/PLAN.md`](../docs/PLAN.md).

## Items
- **Unit tests:** `clean_text`, `split_chunks`, `pick_text`, settings load/save, and socket `dispatch`.
- **Engine tests:** Queue ordering, ready-audio buffer cap (≤ 5), and `stop` clearing everything.
- **Reliability checks:** Reboot test (confirm service and menu bar icon come back automatically) and a 24 h soak test.
- **Optional explorations:** In-process playback (`sounddevice`) instead of `afplay`; unloading the model when idle to free memory.
