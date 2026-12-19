# Implementation Plan

See [PRD.md](PRD.md), [DESIGN.md](DESIGN.md), [PERMISSIONS_AND_SETTINGS.md](PERMISSIONS_AND_SETTINGS.md), and [`roadmap/PRIORITY.md`](../roadmap/PRIORITY.md).

## Status
Updated 2026-12-20. **Epics 01–08, 10–13, and 17** are implemented and verified (126 passing `pytest` tests). Remaining planned work is tracked in `epics/` and `roadmap/PRIORITY.md`.

## Done
- [x] Kokoro on Python 3.12 (`uv`); warm-model background service over Unix domain socket (`~/.kokoro-tts/kokoro.sock`, `0600`)
- [x] Persisted settings (`voice`, `voice_sources`, `speed`, `mode`, `muted`) and `menubar.json` preferences
- [x] Chunked generation, FIFO queue across replies, 5-file buffer cap, refill at 4
- [x] Runtime at `~/.local/share/kokoro-tts/`; LaunchAgents (`com.user.kokoro-tts`, `com.user.kokoro-menubar`)
- [x] `kokoro` CLI (status/start/stop/restart/logs/mute/unmute/skip/clear/pause/resume/toggle-pause/history/replay/mode/voice/speed/say/pronounce)
- [x] Antigravity plugin `kokoro-voice`: global Stop hook + `<speak>` rule
- [x] Speak mode preference: summary (`<speak>` or opening ~300 chars) / whole reply
- [x] **Epic 01:** Mute stops immediately (`clear_all()`) and hook exits early when muted
- [x] **Epic 02:** Global Carbon hotkeys (no Accessibility permission needed) for stop & mute
- [x] **Epic 03:** Selection capture helper + Accessibility guard + zero-permission **Speak with Kokoro** Quick Action Service *(global hotkey kept commented out until `KokoroVoice.app` in Epic 16)*
- [x] **Epic 04:** Shared custom pronunciation dictionary (`~/.kokoro-tts/pronunciations.yaml`) + toggleable built-in rules
- [x] **Epic 05:** Hook skips subagent turns & deduplicates identical replies; backlog-only `clear_queue`; menu bar queue depth badge
- [x] **Epic 06:** Speak Clipboard hotkey (`⌃⌥V`) and `kokoro say --clipboard`
- [x] **Epic 07:** True Pause / Resume via `SIGSTOP`/`SIGCONT`
- [x] **Epic 08:** Bounded speech history (10 replies), `replay`, menu bar **Recent replies**, and `kokoro history` / `replay`
- [x] **Epic 10:** 3-layer `pytest` suite (126 tests), `MAX_READY=5` producer test, hook isolation fix, reboot/24 h soak checklist
- [x] **Epic 11:** Speed Up / Slow Down hotkeys (`⌃⌥=` / `⌃⌥-`, `±0.25×` clamped `0.5–2.5×`)
- [x] **Epic 12:** Per-source voices (`voice_sources` + `resolve_voice` + client `source` tags)
- [x] **Epic 13:** Auto-mute (`context_mute.py`) for screen lock, active microphone (CoreAudio), and Focus/DND (best-effort) with independent runtime state
- [x] **Epic 17:** Menu bar Hotkey Recorder UI (AppKit local key monitor)

## Remaining Epics
- **Epic 09:** Smarter Whole-Reply Filtering (`epics/09-smart-whole-reply-filtering/`)
- **Epic 14:** Save Spoken Text / Selection as MP3 (`epics/14-save-to-mp3/`)
- **Epic 15:** Chrome Extension (Read Web Pages Aloud) (`epics/15-chrome-extension/`) — see [CHROME_EXTENSION_PLAN.md](CHROME_EXTENSION_PLAN.md)
- **Epic 16:** macOS Drag-and-Drop `.app` / `.dmg` Packaging (`epics/16-macos-packaging/`) — see [MACOS_PACKAGING.md](MACOS_PACKAGING.md)

## Manual Verification Pending
- Reboot recovery & 24-hour soak test checklist in [`epics/done/10-tests-and-hardening/CHECKLIST.md`](../epics/done/10-tests-and-hardening/CHECKLIST.md).
- Re-deploy with `./deploy/install.sh` and run smoke checks in [PERMISSIONS_AND_SETTINGS.md](PERMISSIONS_AND_SETTINGS.md#3-how-to-verify-everything-is-working).

## Deferred / Optional Ideas
- In-process playback (`sounddevice`) instead of `afplay`.
- Idle model unload to reclaim ~1 GB RSS when inactive.
