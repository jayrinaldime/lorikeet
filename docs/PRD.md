# PRD: Kokoro Voice for Antigravity

Status: v1 shipped (see status column) · Owner: jr · Updated: 2026-12-12

## 1. Problem
AI replies in the Antigravity IDE are long. Reading all of them is slow and tiring. The user wants to *listen* to what the agent said instead.

## 2. Goal
Every time the agent finishes a turn, a natural-sounding spoken version of the reply plays automatically using the local Kokoro-82M model. No cloud, no cost, no model-load delay per reply.

### Non-goals
- Speech-to-text / voice input.
- Cloud TTS or multi-user hosting.
- Windows/Linux support (macOS only).
- Speaking intermediate text between tool calls (final reply only).

## 3. Scenarios
1. Agent finishes a turn → user hears a summary while looking elsewhere.
2. Agent replies twice in quick succession → both are heard, in order, none lost.
3. User wants a faster or different voice → changes it from the menu bar icon or the `kokoro` command.
4. User prefers the whole reply, or only a summary → switches mode.
5. User is in a meeting → one click mutes it.
6. Mac reboots → service and icon are already running.

## 4. Requirements and status

| ID | Requirement | Status |
|---|---|---|
| R1 | Background service started at login, restarted on crash (launchd). | ✅ |
| R2 | Model loaded once and warmed up; typical first audio ≈ 2–3 s after a reply. | ✅ |
| R3 | Global IDE integration: every workspace, no per-project setup (plugin + hook). | ✅ |
| R4 | **User preference:** speak a short summary (`<speak>` block, fallback: opening ~300 chars) or the whole reply (≤ 6,000 chars). | ✅ |
| R5 | Markdown cleaned before speaking (code blocks, links, tables, emphasis). | ✅ |
| R6 | Requests queued FIFO; a new reply never interrupts earlier ones. | ✅ |
| R7 | Sentence-sized chunks; the next chunk is generated while the previous plays. | ✅ |
| R8 | At most 5 generated audio files buffered; generation resumes when the buffer drops to 4. | ✅ |
| R9 | Settings (voice, speed 0.5–2.5×, mode, mute) persisted across restarts. | ✅ |
| R10 | Settings UI: web page and menu bar icon (voice, speed, mode, mute, stop, icon choice). | ✅ |
| R11 | Hook never blocks or breaks the agent; silent if the service is down. | ✅ |
| R12 | Stop/skip clears playback and queue. | ✅ |
| R13 | `kokoro` command for control from the terminal. | ✅ |
| R14 | Runtime lives on the local disk, not an external volume. | ✅ |
| R15 | Packaged as an Antigravity plugin (toggle in Customizations). | ✅ |
| R16 | Menu bar icon looks native (monochrome template image), user-selectable. | ✅ |
| R17 | Local transport not reachable by web pages / other users (Unix socket). | ✅ done (2026-12-13) |
| R18 | Skip subagent / duplicate replies. | ⏳ not done |
| R19 | "Skip to latest" (drop backlog, keep current). | ⏳ not done |

## 5. Success metrics
- First audio ≤ 2.5 s after turn end (typical), generation faster than real time (measured ≈ 0.5× at 1.0 speed).
- No audible gaps between chunks (generation ≈ 1–1.7 s per chunk vs. 4–8 s of audio per chunk).
- Service survives reboot and idle without manual action.
- Zero agent turns blocked by the hook.

## 6. Risks
| Risk | Mitigation / status |
|---|---|
| External volume not mounted at login | Runtime moved to `~/.local/share/kokoro-tts/`. Done. |
| Transcript not yet written when the Stop hook fires | Works in practice (replies are heard each turn). Add retry if flaky. |
| Backlog of replies | `kokoro skip` / menu "Stop speaking"; "skip to latest" planned. |
| Reading code/tables aloud | `<speak>` summary rule + markdown cleaning. |
| ~1 GB RAM resident | Acceptable; optional idle unload later. |
| Other tools' hooks in global `hooks.json` | Plugin ships its own hook entry; others untouched. |
| Unauthenticated local access | Resolved: Unix socket with `0600` permissions, no TCP port (R17). |
| Agent forgets the `<speak>` tag | Fallback to opening of reply. |
| `<speak>` tag visible in chat | Cannot be hidden from the UI. Accepted. |

## 7. Decisions taken
- Speak mode is a **user preference** (summary or whole reply), default summary.
- **Global** scope via plugin, not per workspace.
- Runtime on **local disk**; project directory is the source repo with an installer.
- Packaged as an **Antigravity plugin**.
- Menu bar icon is a separate process from the service.
