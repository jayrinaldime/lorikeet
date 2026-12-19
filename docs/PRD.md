# PRD: Kokoro Voice for Antigravity

Status: v2 shipped (Epics 01–08, 10–13, 17) · Owner: jr · Updated: 2026-12-20

## 1. Problem
AI replies in the Antigravity IDE are long. Reading all of them is slow and tiring. The user wants to *listen* to what the agent said instead — and control playback effortlessly from anywhere on macOS.

## 2. Goal
Every time the agent finishes a turn, a natural-sounding spoken version of the reply plays automatically using the local Kokoro-82M model. No cloud, no cost, no model-load delay per reply, and zero required special macOS permissions.

### Non-goals
- Speech-to-text / voice input.
- Cloud TTS or multi-user hosting.
- Windows/Linux support (macOS only).
- Speaking intermediate text between tool calls (final reply only).

## 3. Scenarios
1. Agent finishes a turn → user hears a summary while looking elsewhere.
2. Agent replies twice in quick succession → both are heard, in order, none lost.
3. User wants a faster or different voice → changes it from the menu bar, CLI, or `⌃⌥=` / `⌃⌥-` hotkeys.
4. User prefers the whole reply, or only a summary → switches mode.
5. User is in a meeting, locks their Mac, or enables Focus → audio stops/mutes automatically without overwriting manual mute.
6. User missed the last sentence → pauses/resumes or replays from recent history.
7. User wants something read aloud from another app → copies it and hits `⌃⌥V`, or uses **Services → Speak with Kokoro**.
8. Mac reboots → service and menu bar icon come back automatically.

## 4. Requirements and Status

| ID | Requirement | Status |
|---|---|---|
| R1 | Background service started at login, restarted on crash (`launchd`). | ✅ |
| R2 | Model loaded once and warmed up; typical first audio ≈ 2–3 s after a reply. | ✅ |
| R3 | Global IDE integration: every workspace, no per-project setup (plugin + hook). | ✅ |
| R4 | **User preference:** speak a short summary (`<speak>` block, fallback: opening ~300 chars) or the whole reply (≤ 6,000 chars). | ✅ |
| R5 | Markdown cleaned before speaking (code blocks, links, tables, emphasis). | ✅ |
| R6 | Requests queued FIFO; a new reply never interrupts earlier ones. | ✅ |
| R7 | Sentence-sized chunks; the next chunk is generated while the previous plays. | ✅ |
| R8 | At most 5 generated audio files buffered; generation resumes when the buffer drops to 4. | ✅ |
| R9 | Settings (`voice`, `voice_sources`, `speed` 0.5–2.5×, `mode`, `muted`) persisted across restarts. | ✅ |
| R10 | Settings UI: menu bar icon (voice, speed, mode, mute, auto-mute, hotkeys, stop, replay, icon choice). | ✅ |
| R11 | Hook never blocks or breaks the agent; silent if the service is down or muted. | ✅ |
| R12 | Stop/skip clears playback and queue; muting stops playback immediately. | ✅ |
| R13 | `kokoro` command for control from the terminal. | ✅ |
| R14 | Runtime lives on the local disk, not an external volume. | ✅ |
| R15 | Packaged as an Antigravity plugin (toggle in Customizations). | ✅ |
| R16 | Menu bar icon looks native (monochrome template image), user-selectable, with queue badge. | ✅ |
| R17 | Local transport not reachable by web pages / other users (Unix socket `0600`). | ✅ |
| R18 | Skip subagent / duplicate replies. | ✅ (Epic 05) |
| R19 | Backlog-only skip (`clear_queue`: drop backlog, keep current sentence). | ✅ (Epic 05) |
| R20 | Global hotkeys (Stop, Mute, Clipboard, Speed ±) with live Hotkey Recorder UI. | ✅ (Epics 02, 06, 11, 17) |
| R21 | Custom pronunciation dictionary + built-in normalization rules. | ✅ (Epic 04) |
| R22 | True Pause / Resume (`SIGSTOP`/`SIGCONT`) without clearing queue. | ✅ (Epic 07) |
| R23 | Bounded history (10 replies) and replay from menu bar / CLI. | ✅ (Epic 08) |
| R24 | Per-source voice overrides (`reply`, `selection`, `clipboard`, `cli`, `extension`). | ✅ (Epic 12) |
| R25 | Context auto-mute (screen lock, active microphone, Focus/DND) independent of manual mute. | ✅ (Epic 13) |
| R26 | Automated `pytest` safety net (unit + mocked engine/socket tests). | ✅ (Epic 10) |
| R27 | Smarter whole-reply filtering (stack traces, JSON, long paths). | ⏳ Epic 09 |
| R28 | Save spoken text / selection as MP3. | ⏳ Epic 14 |
| R29 | Chrome Extension (read web pages aloud). | ⏳ Epic 15 |
| R30 | Self-contained macOS `.app` / `.dmg` (also unlocks global Speak Selection hotkey). | ⏳ Epic 16 |

## 5. Success Metrics
- First audio ≤ 2.5 s after turn end (typical), generation faster than real time.
- No audible gaps between chunks.
- Service survives reboot and idle without manual action.
- Zero agent turns blocked by the hook.
- Zero required special macOS permissions for default features.

## 6. Risks
| Risk | Mitigation / status |
|---|---|
| External volume not mounted at login | Runtime moved to `~/.local/share/kokoro-tts/`. Done. |
| Transcript truncated in compact JSONL | Falls back to sibling `transcript_full.jsonl`. Done. |
| Backlog of replies | `kokoro skip`, `kokoro clear`, and `⌃⌥S`. Done. |
| Reading code/tables aloud | `<speak>` summary rule + markdown cleaning (Epic 09 improves full mode). |
| ~1 GB RAM resident | Acceptable; optional idle unload later. |
| Unauthenticated local access | Resolved: Unix socket with `0600` permissions, no TCP port (R17). |
| Accessibility permission scope on shared Python | Speak Selection hotkey disabled until `KokoroVoice.app` (Epic 16); use `⌃⌥V` or Quick Action. |
| Focus / DND file blocked by TCC | Fails safely to inactive; optional Full Disk Access documented in [PERMISSIONS_AND_SETTINGS.md](PERMISSIONS_AND_SETTINGS.md). |

## 7. Decisions Taken
- Speak mode is a **user preference** (summary or whole reply), default summary.
- **Global** scope via plugin, not per workspace.
- Runtime on **local disk**; project directory is the source repo with an installer.
- Menu bar icon is a separate process from the service.
- Auto-mute reasons are runtime-only and never overwrite manual `muted` in `settings.json`.
- Carbon global hotkeys and AppKit local key monitor avoid Accessibility permissions.
