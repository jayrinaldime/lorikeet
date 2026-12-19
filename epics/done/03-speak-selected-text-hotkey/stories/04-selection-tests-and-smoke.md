# Story 03.04: Selection Capture Tests & Cross-App Smoke Checklist

## Story
As a developer, I want unit tests for the selection helper and a manual checklist across common macOS apps.

## Scope / Technical Notes
- File: `tests/test_selection.py`
- Cover successful capture + restore, unchanged clipboard, timeout, non-text previous clipboard, and missing Accessibility permission.

## Acceptance Criteria
- [x] `uv run pytest tests/test_selection.py` passes.
- [ ] Manual check passes in Chrome, Preview (PDF), editor, and Notes.

## Tests
- `uv run pytest tests/test_selection.py`.
