# Auto-Mute (Calls, Focus & Lock Screen)

- **Status:** Idea
- **Priority:** Low

## Problem / Goal
It's easy to forget to mute Kokoro before joining a call, stepping away from your Mac, or enabling Do Not Disturb—leading to awkward audio interruptions.

## Proposal
Add optional, toggleable context checks (either in [`menubar.py`](../menubar.py) or a lightweight polling thread in [`server.py`](../server.py)):
1. **Screen lock / sleep:** Listen for macOS distributed notifications (`com.apple.screenIsLocked` / `screenIsUnlocked`) and auto-mute while locked.
2. **Focus / Do Not Disturb:** Check macOS Focus state (when accessible without special permissions) and suppress TTS while Focus is active.
3. **Active microphone / call detection:** Detect active audio input devices (e.g., Zoom, Google Meet, Teams) and auto-mute until the mic turns off.

Keep an explicit "manual override" behavior so auto-unmuting never turns sound back on if *you* manually muted it.

## Open Questions
- Which triggers are most useful to start with (screen lock is the simplest and most reliable)?
- Should auto-mute temporarily suppress playback without overwriting your saved `muted` flag in `settings.json`?
