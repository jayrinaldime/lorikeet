# Story 03.02: Accessibility Permission Check

## Story
As a user, if macOS Accessibility permission hasn't been granted yet, I want a clear notice telling me how to enable it rather than the hotkey silently doing nothing.

## Scope / Technical Notes
- Files: `selection.py`, [`menubar.py`](../../../../menubar.py)
- Check `AXIsProcessTrusted()` via `ApplicationServices` before attempting synthetic `Cmd+C`.
- Log a clear message and surface a helpful menu bar notification/hint once when permission is missing.

## Acceptance Criteria
- [x] Returns safely without raising exceptions when Accessibility permission is missing.
- [x] Logs actionable instructions pointing to **System Settings → Privacy & Security → Accessibility**.
- [x] Does not spam repeated popups/notifications on every keypress.

## Tests
- Unit test with mocked `is_trusted=False`.
