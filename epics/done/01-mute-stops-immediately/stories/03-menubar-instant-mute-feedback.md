# Story 01.03: Update Menu Bar Icon Immediately on Mute Toggle

## Story
As a user, when I click **Mute** in the menu bar, I want the icon and menu label to reflect the new state right away rather than waiting for the next polling timer tick.

## Scope / Technical Notes
- File: [`menubar.py`](../../../../menubar.py)
- After `self.post("settings_set", muted=...)` succeeds inside `toggle_mute()`, update `self.settings["muted"]` and trigger the icon/menu state refresh immediately.

## Acceptance Criteria
- [x] Clicking **Mute** switches the menu bar icon to the faded-slash muted state immediately.
- [x] Clicking again unmutes and restores the active icon immediately.
- [x] If the service is unreachable, the UI does not crash and shows the existing disconnected state.

## Tests
- Manual check via menu bar click; automated check if `menubar.py` state helper is extracted later.
