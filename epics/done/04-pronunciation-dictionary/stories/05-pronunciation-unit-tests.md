# Story 04.05: Unit Tests for Pronunciation Dictionary

## Story
As a developer, I want comprehensive `pytest` coverage of YAML loading, toggles, per-book overrides, and built-in rules so pronunciation fixes never regress.

## Scope / Technical Notes
- File: `tests/test_pronunciations.py`

## Acceptance Criteria
- [x] Covers `kubectl` → `cube c t l` and confirms `mykubectl` is untouched.
- [x] Covers `enabled: false` skipping and per-book override precedence.
- [x] Covers all 6 built-in rules (including `citations` default off).
- [x] Covers live mtime reload and malformed YAML fallback.
- [x] `uv run pytest tests/test_pronunciations.py` passes.

## Tests
- `uv run pytest tests/test_pronunciations.py`.
