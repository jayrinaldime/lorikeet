# Roadmap

Feature ideas and planned work for this application. Add one Markdown file per feature (e.g., `feature-name.md`).

## Suggested template

```markdown
# Feature Name

- **Status:** Idea | Planned | In Progress | Done
- **Priority:** High | Medium | Low

## Problem / Goal
Why this feature is worth building.

## Proposal
High-level approach, UX, or technical notes.

## Open Questions
Anything still to decide.
```

## Features

See [PRIORITY.md](PRIORITY.md) for the phased implementation order.

### Controls & Playback
- [Global Hotkeys (Stop & Mute Toggle)](global-stop-hotkey.md) — System-wide keyboard shortcuts to stop/clear the queue and toggle mute/unmute from any app.
- [Mute Stops Immediately & Rejects Requests](pause-incoming-tts.md) — Upgrade Mute to immediately stop playback, clear the queue, and skip hook/server processing while keeping the service running.
- [Rewind / Re-read Recent Speech](rewind-replay.md) — Replay what was just said with configurable rewind behavior (last reply, chunk, time offset, or history list).

### Integrations & Packaging (from `docs/`)
- [Chrome Extension (Read Web Pages Aloud)](chrome-extension.md) — Local authenticated HTTP endpoint + MV3 extension to read selections and pages aloud.
- [macOS Drag-and-Drop `.app` / `.dmg` Packaging](macos-packaging.md) — Self-contained `KokoroVoice.app` bundle with embedded Python.
- [Hook & Queue Improvements](hook-and-queue-improvements.md) — Backlog-only skip, subagent filtering/dedup, queue badge, and doc sync.

### Quality & Hardening (from `docs/`)
- [Tests & Hardening](tests-and-hardening.md) — Unit tests, queue engine tests, reboot/soak checks, and optional playback/idle-unload ideas.

## Related docs

Full reference plans and guides in [`docs/`](../docs/):
- [`docs/PLAN.md`](../docs/PLAN.md)
- [`docs/CHROME_EXTENSION_PLAN.md`](../docs/CHROME_EXTENSION_PLAN.md)
- [`docs/MACOS_PACKAGING.md`](../docs/MACOS_PACKAGING.md)
