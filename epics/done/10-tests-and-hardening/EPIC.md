# Epic 10: Tests & Hardening

- **Status:** Done
- **Priority:** Medium *(start `pytest` foundation alongside Phase 1)*
- **Phase:** 2 (foundation starts in Phase 1)
- **Roadmap:** [`roadmap/tests-and-hardening.md`](../../../roadmap/done/tests-and-hardening.md)
- **Dependencies:** None

## Goal
Build a fast, reliable 3-layer `pytest` test suite (no model loading, no audio playback) plus basic reliability checks so every feature can be implemented and refactored safely.

## Technical Design
- Add `pytest` to dev dependencies in `pyproject.toml`.
- Keep tests in `tests/` matching the 3-layer strategy:
  1. Pure unit tests (`server.py`, `speak_hook.py`, `pronunciations.py`, `hotkeys.py`, `selection.py`).
  2. Mocked engine & temp Unix socket integration tests (`tmp_path/kokoro.sock`, stubbed Kokoro + `Popen`).
  3. Manual smoke & reliability checklists (reboot recovery, 24 h soak test, optional `sounddevice` / idle model unload explorations).

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-pytest-setup-and-server-units.md) | Set up `pytest` and pure unit tests for `server.py` | `pyproject.toml`, `tests/test_server_units.py` |
| [02](stories/02-mocked-engine-and-socket-tests.md) | Mocked queue engine & temp Unix socket tests | `tests/test_engine_and_socket.py` |
| [03](stories/03-speak-hook-tests.md) | Unit tests for `speak_hook.py` | `tests/test_speak_hook.py` |
| [04](stories/04-reboot-and-soak-checklist.md) | Reboot recovery and 24 h soak test checklist | `epics/10-tests-and-hardening/` |

## Testing Plan
- Run `uv run pytest` cleanly on every commit/epic (target < 3 seconds total).
