# Implementation Plan

See [PRD.md](PRD.md) and [DESIGN.md](DESIGN.md).

## Status
Shipped and live: launchd service, global plugin, summary/whole-reply preference, queue with 5-file buffer, menu bar icon with icon picker, `kokoro` command, README, Unix-socket transport (HTTP removed 2026-12-13). Open work is in the sections below.

## Done
- [x] Kokoro on Python 3.12 (uv); warm-model background service (FastAPI at first, now a Unix socket)
- [x] Persisted settings (voice, speed, mode, mute); the HTML settings page was later removed
- [x] Chunked generation, FIFO queue across replies, 5-file buffer, refill at 4
- [x] Runtime moved to `~/.local/share/kokoro-tts/`; LaunchAgent (login + restart on crash)
- [x] `kokoro` CLI (status/start/stop/restart/logs/mute/unmute/mode/voice/speed/say/skip; `ui` later removed)
- [x] Antigravity plugin `kokoro-voice`: global Stop hook + `<speak>` rule
- [x] Speak mode preference: summary (`<speak>` or opening ~300 chars) / whole reply
- [x] Menu bar app: status, mute, mode, speed, voice, stop, restart, native template icon, 10 icon choices
- [x] `deploy/install.sh` (idempotent), README, PRD, design
- [x] Bug fix: spaCy model as a direct dependency (startup crash in the uv venv)
- [x] HTTP replaced by a Unix domain socket (`~/.kokoro-tts/kokoro.sock`, `0600`); FastAPI/uvicorn, settings page, `/tts` and `kokoro ui` removed; shared `kokoro_client.py`

## Next (small)
1. `skip` socket command and a menu item: drop the backlog but keep the sentence being spoken.
2. Hook: skip subagent turns; de-duplicate identical replies.
3. Show queue depth in the menu bar (status line already shows "speaking (n queued)"; consider a badge).
4. Update docs/README when any of the above ships.

## Tests and hardening (not done)
- Unit tests: `clean_text`, `split_chunks`, `pick_text`, settings load/save, socket `dispatch`.
- Engine tests: ordering, cap ≤ 5, stop clears everything.
- Reboot test (service and icon come back) and a 24 h soak.
- Optional: in-process playback (sounddevice) instead of `afplay`; unload model when idle.

## Done: replace HTTP with a Unix domain socket (shipped 2026-12-13)

Verified: protocol and error replies, socket `0600` / directory `0700`, nothing on port 8000, hook end-to-end, CLI, refusal to start a second instance, SIGTERM cleanup, stale-socket recovery after `kill -9`. Decision on the open question below: no HTTP debug mode (`kokoro_client.py <cmd> [json]` covers debugging). Still to check by hand: menu bar items after the change.

Original plan, kept for reference:

**Why:** the model must stay resident, so the background process stays. Only the transport changes.
- Security: today any local process or web page in the browser can reach `127.0.0.1:8000` (speak text, change settings, stop playback). A socket file at `~/.kokoro-tts/kokoro.sock` with mode `0600` is reachable only by this user and never by web pages.
- No TCP port to clash with other tools.
- Lighter: drop FastAPI / uvicorn / pydantic for the standard library; faster startup, fewer dependencies.
- Simpler: remove the HTML settings page (the menu bar icon and `kokoro` CLI replace it), the `/tts` debug endpoint and other HTTP-only parts.
- Not a speed win: generation is ~1 s per chunk, HTTP overhead is ~1 ms.

**Scope:**
1. Protocol: newline-delimited JSON over the socket, e.g. `{"cmd":"reply","text":"..."}`; commands `reply`, `speak`, `stop`, `settings_get`, `settings_set`, `queue`, `health`.
2. Server: `asyncio` (or `socketserver`) front end that calls the existing queue engine unchanged; create socket with `0600`, remove stale socket on start.
3. Clients: update `speak_hook.py`, `menubar.py` and the `kokoro` CLI to use a small shared client module. Drop `kokoro ui`. Keep `kokoro say` / `status`.
4. Packaging: remove `fastapi` / `uvicorn` deps; keep launchd plist, plugin and settings file as they are.
5. Keep the menu bar icon a separate process (a crash in one should not take down the other).
6. Verify: hook still speaks after a real agent turn, menu bar controls work, `kokoro status` works, other users/web pages cannot connect, stale-socket recovery after a crash.

**Risk:** low (transport only). Expect a short service restart during rollout.
**Open question:** keep an optional, off-by-default local HTTP mode for debugging? (current leaning: no).
