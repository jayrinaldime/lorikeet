# Feature Priority Queue

Ordered by **daily impact**, **effort**, and **dependencies**. Check items off as they ship.

## Phase 1 — Quick Daily-Use Wins

1. [ ] **[Mute Stops Immediately & Rejects Requests](pause-incoming-tts.md)** (`High`, small)
   - Call `clear_all()` when `muted` is set to `true` in `server.py`.
   - Exit early in `speak_hook.py` when `muted` is `true` so transcripts aren't parsed or sent over the socket.
   - Prerequisite for the mute hotkey to feel right immediately.

2. [ ] **[Global Hotkeys (Stop & Mute Toggle)](global-stop-hotkey.md)** (`High`, small–medium)
   - System-wide shortcuts (works in every app) for **Stop & Clear Queue** and **Mute / Unmute Toggle**.
   - Prefer Carbon `RegisterEventHotKey` inside `menubar.py` so no Accessibility permissions or extra processes are needed.

3. [ ] **[Hook & Queue Improvements](hook-and-queue-improvements.md)** (`Medium`, small)
   - Skip subagent turns and de-duplicate identical replies in `speak_hook.py`.
   - Backlog-only `skip` (keep current sentence playing, drop queued chunks).
   - Optional queue depth badge in `menubar.py` and doc sync.

## Phase 2 — Playback Feature & Safety Net

4. [ ] **[Rewind / Re-read Recent Speech](rewind-replay.md)** (`Medium`, medium)
   - Retain a bounded history of recent spoken replies/chunks so you can replay what you missed.
   - Requires choosing the preferred rewind mode first (last reply, chunk, N seconds, or history list).

5. [ ] **[Tests & Hardening](tests-and-hardening.md)** (`Medium`, medium)
   - Unit tests (`clean_text`, `split_chunks`, `pick_text`, settings load/save, socket `dispatch`).
   - Engine tests (ordering, cap ≤ 5, `stop`/mute clearing everything).
   - Reboot test and 24 h soak test; optional `sounddevice` playback and idle model unload.

## Phase 3 — Larger New Surfaces & Distribution

6. [ ] **[Chrome Extension (Read Web Pages Aloud)](chrome-extension.md)** (`Medium`, large)
   - Local loopback HTTP listener with Bearer token auth (`~/.kokoro-tts/token`, `0600`) + MV3 extension under `extension/`.
   - Full spec in [`docs/CHROME_EXTENSION_PLAN.md`](../docs/CHROME_EXTENSION_PLAN.md).

7. [ ] **[macOS Drag-and-Drop `.app` / `.dmg` Packaging](macos-packaging.md)** (`Low`, large)
   - Self-contained `KokoroVoice.app` bundle with embedded `python-build-standalone` and `.venv`.
   - Full guide in [`docs/MACOS_PACKAGING.md`](../docs/MACOS_PACKAGING.md).
   - Best done last once the core feature set settles.
