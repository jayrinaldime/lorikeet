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
- [True Pause / Resume](pause-resume.md) — Freeze playback mid-queue and pick up right where you left off without wiping the queue.
- [Rewind / Re-read Recent Speech](rewind-replay.md) — Replay what was just said with configurable rewind behavior (last reply, chunk, time offset, or history list).
- [Speak Selected Text Hotkey](speak-selection-hotkey.md) — OS-level hotkey to read any highlighted text aloud in any macOS app while running in the background.
- [Speak Clipboard Hotkey](speak-clipboard-hotkey.md) — Zero-permission hotkey to speak whatever plain text is already on your clipboard.
- [Speed Up / Slow Down Hotkeys](speed-control-hotkeys.md) — Adjust playback speed on the fly with global shortcuts.

### Speech Quality & Context
- [Custom Pronunciation Dictionary](pronunciation-dictionary.md) — Fix mispronounced acronyms, names, and technical terms via `~/.kokoro-tts/pronunciations.yaml`.
- [Smarter Whole-Reply Filtering](smart-whole-reply-filtering.md) — Collapse noisy code blocks, stack traces, JSON blobs, long paths, and URLs in whole-reply mode.
- [Per-Source Voices](per-source-voices.md) — Assign distinct voices for agent replies, highlighted selections, clipboard, and browser reading.
- [Auto-Mute (Calls, Focus & Lock Screen)](auto-mute-context.md) — Automatically mute during calls, Focus/Do Not Disturb, or screen lock.

### Export, Integrations & Packaging
- [Save Spoken Text / Selection as MP3](save-to-mp3.md) — Export a highlighted passage or reply as an MP3 using the existing audiobook pipeline.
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
