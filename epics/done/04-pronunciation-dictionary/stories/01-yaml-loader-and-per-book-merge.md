# Story 04.01: Shared YAML Dictionary Loader & Per-Book Merge

## Story
As a user, I want one easy-to-edit YAML file (`~/.kokoro-tts/pronunciations.yaml`) that supports comments, per-word enable/disable, and per-book overrides without fragile JSON syntax.

## Scope / Technical Notes
- Files: `pronunciations.py`, `pyproject.toml` (ensure `pyyaml` dependency is declared).
- Parse global YAML + optional per-book YAML (`<book-stem>.pronunciations.yaml` or `pronunciations.yaml` in the same folder).
- Support `enabled: true|false` per entry and shorthand `word: replacement`.
- Cache loaded rules by `(path, mtime)` for live reload in `server.py`.
- Whole-word (`\b...\b`) matching only for user entries.

## Acceptance Criteria
- [x] Loads valid YAML with comments, shorthand entries, and `{say, enabled}` entries.
- [x] Per-book file overrides global entries, including disabling a global word for one book.
- [x] Missing YAML file behaves as an empty dictionary (no errors).
- [x] Malformed YAML logs a clear warning and keeps previous valid rules / skips cleanly without crashing.
- [x] `enabled: false` entries are ignored.

## Tests
- Unit tests in `tests/test_pronunciations.py`.
