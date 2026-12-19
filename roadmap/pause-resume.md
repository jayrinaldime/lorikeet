# True Pause / Resume

- **Status:** Idea
- **Priority:** Medium

## Problem / Goal
Right now you can **Stop** (which wipes the queue) or **Mute** (which blocks future requests). If someone walks in or a call starts while you're listening to a long reply or highlighted article, there is no way to freeze playback and pick up right where you left off.

## Proposal
- Add a `pause` / `resume` / `toggle_pause` command in [`server.py`](../server.py).
- Pause/resume the active playback process (`SIGSTOP` / `SIGCONT` on `afplay`, or native pause/resume if moving to `sounddevice` / `AVAudioPlayer`) while keeping `pending` and `audio_q` intact.
- Expose **Pause / Resume** in [`menubar.py`](../menubar.py), [`deploy/kokoro`](../deploy/kokoro) (`kokoro pause` / `kokoro resume`), and optionally via a global hotkey alongside [Global Hotkeys (Stop & Mute Toggle)](global-stop-hotkey.md).

## Open Questions
- While paused, should incoming Antigravity replies still queue up behind the paused item or be skipped?
- Should pausing keep the current audio chunk paused mid-sentence (`SIGSTOP`/`SIGCONT`) or restart that chunk on resume?
