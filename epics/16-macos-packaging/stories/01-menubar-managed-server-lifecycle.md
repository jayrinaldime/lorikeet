# Story 16.01: Manage `server.py` as a Child Subprocess of `menubar.py`

## Story
As a packaged `.app` user, I want launching the menu bar app to start the TTS service automatically and quitting it to shut the service down cleanly.

## Scope / Technical Notes
- File: [`menubar.py`](../../../menubar.py)
- Add optional embedded-app mode where `menubar.py` spawns/restarts/stops `server.py` via `subprocess.Popen` (logging to `~/Library/Logs/KokoroVoice.log`).
- Ensure `atexit` / `SIGTERM` cleans up the child process.

## Acceptance Criteria
- [ ] Launching starts `server.py` cleanly.
- [ ] Restart terminates the old subprocess and spawns a new one.
- [ ] Quitting never leaves an orphaned `server.py` process.

## Tests
- Manual launch/restart/quit check.
