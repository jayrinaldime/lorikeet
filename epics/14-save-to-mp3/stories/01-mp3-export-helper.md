# Story 14.01: Reusable Text-to-MP3 Export Helper

## Story
As a developer, I want a clean helper that synthesizes text (with `clean_text` + pronunciation dict) and encodes it to an MP3 file.

## Scope / Technical Notes
- File: `audio_export.py` (or inside `server.py`)
- Reuse the same MP3 encoding settings used by [`epub2audio.py`](../../../epub2audio.py).
- Generate safe timestamped filenames (e.g., `kokoro-20261220-013000.mp3`).

## Acceptance Criteria
- [ ] Produces a valid, playable MP3 file without leaving temp WAV files behind.
- [ ] Sanitizes filenames and avoids overwriting existing files.

## Tests
- Unit tests for filename generation and cleanup with mocked synthesis.
