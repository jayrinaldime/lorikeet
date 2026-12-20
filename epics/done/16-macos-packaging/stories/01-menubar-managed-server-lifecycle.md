# Story 16.01: Manage `server.py` as a Child Subprocess of `menubar.py`

## Story
As a packaged `.app` user, I want launching the menu bar app to start the TTS service automatically and quitting it to shut the service down cleanly.

## Scope / Technical Notes
- File: [`src/kokoro_voice/controllers/menubar.py`](../../../../src/kokoro_voice/controllers/menubar.py), [`src/kokoro_voice/controllers/app_runtime.py`](../../../../src/kokoro_voice/controllers/app_runtime.py)
- Add optional embedded-app mode (`KOKORO_EMBEDDED=1`) where `menubar.py` spawns/restarts/stops `kokoro_voice.server` via `ServerProcessManager` / `subprocess.Popen` (logging to `~/Library/Logs/KokoroVoice.log`, downloading model weights into `~/Library/Application Support/KokoroVoice/hf_cache` on first launch).
- Ensure `atexit` / `SIGTERM` cleans up the child process.

## Acceptance Criteria
- [x] Launching starts `kokoro_voice.server` cleanly (unit-tested; manual `.app` smoke test pending in Story 16.04).
- [x] Restart terminates the old subprocess and spawns a new one.
- [x] Quitting never leaves an orphaned server process.

## Tests
- Manual launch/restart/quit check.
