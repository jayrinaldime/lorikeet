# Feature Priority Queue

Ordered by **priority**, **daily impact**, **effort**, and **dependencies**. Check items off as they ship.

## Phase 1 — High-Priority Daily-Use Wins

1. [x] **[Mute Stops Immediately & Rejects Requests](done/pause-incoming-tts.md)** (`High`, small)
   - Call `clear_all()` when `muted` is set to `true` in `server.py`.
   - Exit early in `speak_hook.py` when `muted` is `true` so transcripts aren't parsed or sent over the socket.
   - Prerequisite for the mute hotkey to feel right immediately.

2. [ ] **[Global Hotkeys (Stop & Mute Toggle)](global-stop-hotkey.md)** (`High`, small–medium)
   - System-wide shortcuts (works in every app) for **Stop & Clear Queue** and **Mute / Unmute Toggle**.
   - Prefer Carbon `RegisterEventHotKey` inside `menubar.py` so no Accessibility permissions or extra processes are needed.

3. [ ] **[Speak Selected Text Hotkey](speak-selection-hotkey.md)** (`High`, small–medium)
   - OS-level hotkey to grab highlighted text in any app (while Kokoro runs in the background) and send it to `speak` over the Unix socket.
   - Reuses the global hotkey infrastructure from #2 and covers "read selection" across all apps (not just Chrome).

4. [ ] **[Custom Pronunciation Dictionary](pronunciation-dictionary.md)** (`High`, small–medium) *(spec ready)*
   - Shared `~/.kokoro-tts/pronunciations.yaml` for `server.py`, `epub2audio.py`, and `pdf2audio.py` with per-word enable/disable and per-book YAML overrides.
   - Plain whole-word matching for YAML entries (`kubectl` → `cube c t l`), plus built-in toggleable rules: Roman numeral headings, Figure/Table/Equation refs, version numbers, units & ranges, commit hashes/UUIDs, and opt-in citations/footnotes *(off by default)*.

## Phase 2 — Playback Features, Filtering & Safety Net

5. [ ] **[Hook & Queue Improvements](hook-and-queue-improvements.md)** (`Medium`, small)
   - Skip subagent turns and de-duplicate identical replies in `speak_hook.py`.
   - Backlog-only `skip` (keep current sentence playing, drop queued chunks).
   - Optional queue depth badge in `menubar.py` and doc sync.

6. [ ] **[Speak Clipboard Hotkey](speak-clipboard-hotkey.md)** (`Medium`, small)
   - Zero-permission sibling shortcut to read whatever plain text is already on the clipboard.

7. [ ] **[True Pause / Resume](pause-resume.md)** (`Medium`, small–medium)
   - Freeze current playback and resume without wiping the queue (`SIGSTOP`/`SIGCONT` or native audio pause).

8. [ ] **[Rewind / Re-read Recent Speech](rewind-replay.md)** (`Medium`, medium)
   - Retain a bounded history of recent spoken replies/chunks so you can replay what you missed.
   - Requires choosing the preferred rewind mode first (last reply, chunk, N seconds, or history list).

9. [ ] **[Smarter Whole-Reply Filtering](smart-whole-reply-filtering.md)** (`Medium`, small)
   - Collapse noisy code blocks, stack traces, JSON blobs, long paths, and URLs in whole-reply mode.

10. [ ] **[Tests & Hardening](tests-and-hardening.md)** (`Medium`, medium) *(start `pytest` foundation alongside Phase 1)*
    - 3-layer strategy: fast unit tests, mocked engine/socket tests (`tmp_path/kokoro.sock`), and short manual smoke checklists per epic.
    - Reboot test and 24 h soak test; optional `sounddevice` playback and idle model unload.

## Phase 3 — Quality-of-Life Extras, New Surfaces & Distribution

11. [ ] **[Speed Up / Slow Down Hotkeys](speed-control-hotkeys.md)** (`Low`, small)
    - Global shortcuts to nudge speed by `±0.25×` without opening the menu bar.

12. [ ] **[Per-Source Voices](per-source-voices.md)** (`Low`, small)
    - Distinct voices for `reply`, `selection`, `clipboard`, and `extension` sources.

13. [ ] **[Auto-Mute (Calls, Focus & Lock Screen)](auto-mute-context.md)** (`Low`, medium)
    - Optional automatic muting on screen lock, Focus/DND, or active microphone/call.

14. [ ] **[Save Spoken Text / Selection as MP3](save-to-mp3.md)** (`Low`, medium)
    - Export text or the last reply as an MP3 reusing the existing `epub2audio.py` / `pdf2audio.py` pipeline.

15. [ ] **[Chrome Extension (Read Web Pages Aloud)](chrome-extension.md)** (`Medium`, large)
    - Local loopback HTTP listener with Bearer token auth (`~/.kokoro-tts/token`, `0600`) + MV3 extension under `extension/`.
    - Full spec in [`docs/CHROME_EXTENSION_PLAN.md`](../docs/CHROME_EXTENSION_PLAN.md).

16. [ ] **[macOS Drag-and-Drop `.app` / `.dmg` Packaging](macos-packaging.md)** (`Low`, large)
    - Self-contained `KokoroVoice.app` bundle with embedded `python-build-standalone` and `.venv`.
    - Full guide in [`docs/MACOS_PACKAGING.md`](../docs/MACOS_PACKAGING.md).
    - Best done last once the core feature set settles.
