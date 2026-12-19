# Story 13.03: Focus / Do Not Disturb Auto-Mute

## Story
As a user, I want an optional toggle to respect macOS Focus / Do Not Disturb mode.

## Scope / Technical Notes
- File: `context_mute.py`
- Use a reliable, low-maintenance macOS Focus check; skip gracefully if OS permissions restrict access.

## Acceptance Criteria
- [ ] Configurable toggle (off or opt-in cleanly if unsupported on macOS version).
- [ ] Never crashes `menubar.py` if Focus state is unavailable.

## Tests
- Manual check toggling Do Not Disturb.
