# Story 03.01: Clipboard Copy-and-Restore Helper

## Story
As a user, I want highlighted text captured from any app without losing whatever I already had copied on my clipboard.

## Scope / Technical Notes
- File: `selection.py`
- Implement `capture_selected_text(pasteboard=..., send_copy=..., timeout=0.2)` with dependency-injected pasteboard and copy callbacks so it is easy to unit-test.
- Preserve existing clipboard contents and restore them after reading the new selection.
- Handle empty/unchanged `changeCount` and non-text clipboard items safely.

## Acceptance Criteria
- [x] Captures newly copied plain text when `changeCount` increments within timeout.
- [x] Restores the previous clipboard contents right after reading the selection.
- [x] Returns `""` silently when nothing is selected (`changeCount` unchanged).
- [x] Restores previous clipboard even if an exception occurs while reading.

## Tests
- Unit tests with fake pasteboard and fake `send_copy` function in `tests/test_selection.py`.
