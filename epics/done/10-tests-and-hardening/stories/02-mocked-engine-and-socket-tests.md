# Story 10.02: Mocked Engine & Temp Unix Socket Tests

## Story
As a developer, I want integration tests verifying FIFO ordering, the 5-file buffer cap, `stop` clearing, and socket round trips without playing real audio.

## Scope / Technical Notes
- File: `tests/test_engine_and_socket.py`
- Stub Kokoro generation and `subprocess.Popen` (`afplay`).
- Spin up Unix socket server against `tmp_path/kokoro.sock` and call it via `kokoro_client.py`.

## Acceptance Criteria
- [x] Verifies FIFO ordering across multiple replies.
- [x] Verifies `ready_audio` buffer never exceeds `MAX_READY` (5).
- [x] Verifies `stop` kills playback, drops pending/ready items, and deletes temp files.
- [x] Verifies real `kokoro_client` JSON protocol round trips over temp socket.

## Tests
- `uv run pytest tests/test_engine_and_socket.py`.
