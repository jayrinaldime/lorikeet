# Rewind / Re-read Recent Speech

- **Status:** Idea
- **Priority:** Medium

## Problem / Goal
If you miss part of what the LLM just said (or got distracted for a moment), there is currently no way to go back and hear it again.

The goal is a **rewind / replay feature** that lets you re-read what was just said so you can catch it again — with a way to choose **how** it rewinds.

## Current Behavior (Gap Analysis)
- In [`server.py`](../server.py), `enqueue()` splits text into chunks and pushes them to `pending`.
- `player_loop()` plays each synthesized audio file via `afplay` and immediately deletes it with `os.unlink(path)`.
- No history of spoken replies or chunks is retained once played or cleared.

## Proposal
Keep a small, bounded **recent speech history** (ring buffer in memory, optionally persisted in `~/.kokoro-tts/` for the session) of recently spoken items (full text, chunks, voice, and speed).

Support one or more rewind modes (to be chosen/configured):
1. **Replay last reply:** Re-queue the entire last spoken reply (summary or full text, depending on what was spoken).
2. **Step back by chunk/sentence:** Go back 1 (or N) chunks from the current or last position and replay from there.
3. **Skip back by time (e.g., 10s / 15s):** Restart audio from N seconds earlier within the current/previous clip (requires switching from fire-and-forget `afplay` or keeping audio cached and seeking with a player/library like `afplay` offset alternative / `AVAudioPlayer` / `ffplay`).
4. **History list:** Expose the last N replies (e.g., last 5–10) in [`menubar.py`](../menubar.py) and `kokoro history` / `kokoro replay <n>` so you can pick a specific one to hear again.

## Integration Points
- **Socket commands** in [`server.py`](../server.py): e.g., `replay` / `rewind` (with optional `mode`, `steps`, or `index`) and `history`.
- **Menu bar** in [`menubar.py`](../menubar.py): **Replay last** item and optional **Recent replies** submenu.
- **CLI** in [`deploy/kokoro`](../deploy/kokoro): e.g., `kokoro replay [n]` or `kokoro rewind`.
- **Global hotkey** (optional): pair with [Global Hotkeys (Stop & Mute Toggle)](global-stop-hotkey.md) so you can hit a key from any app to catch what you missed.

## Open Questions
- **Preferred rewind style:** Do you want to jump back to the start of the **last reply**, step back by **sentence/chunk**, rewind by **N seconds**, or **pick from a list** of recent replies (or a mix)?
- **Interrupt vs. queue:** When triggering rewind while something is currently speaking, should it immediately interrupt and play the rewound part, or wait in the queue?
- **While muted:** Should an explicit manual rewind/replay play even if muted, or respect mute?
- **Audio vs. text cache:** Should we re-synthesize from saved text (simpler, zero extra disk space, respects current voice/speed) or cache the last few audio files for instant zero-latency replay?
- **History size:** How many recent replies/chunks should be kept (e.g., last 5 or 10)?
