# Story 04.03: Integrate Dictionary into `server.py`, `epub2audio.py`, and `pdf2audio.py`

## Story
As a user, I want my pronunciation dictionary and rules applied automatically across live speech and both audiobook conversion scripts.

## Scope / Technical Notes
- Files: [`server.py`](../../../../server.py), [`epub2audio.py`](../../../../epub2audio.py), [`pdf2audio.py`](../../../../pdf2audio.py)
- Call `apply_pronunciations(text, ...)` inside `server.py`'s `clean_text()` (with live mtime reload).
- Load global + sibling per-book override YAML in `epub2audio.py` and `pdf2audio.py` before synthesis.
- Ensure `deploy/install.sh` copies `pronunciations.py` into `~/.local/share/kokoro-tts/`.

## Acceptance Criteria
- [x] `server.py` applies enabled entries and reloads automatically when `pronunciations.yaml` is saved.
- [x] `epub2audio.py` and `pdf2audio.py` apply global YAML merged with sibling per-book override.
- [x] `deploy/install.sh` includes `pronunciations.py` in the deployed runtime.

## Tests
- Integration tests verifying `clean_text()` applies dictionary rules; unit test for book override discovery.
