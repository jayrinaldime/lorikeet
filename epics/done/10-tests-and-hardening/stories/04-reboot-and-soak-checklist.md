# Story 10.04: Reboot & 24-Hour Soak Test Checklist

## Story
As a user, I want confidence that both `launchd` agents survive reboots and a full day of use without memory leaks or leftover temp files.

## Scope / Technical Notes
- Manual verification recorded in logs/notes.

## Acceptance Criteria
- [ ] After a Mac reboot, both `com.user.kokoro-tts` and `com.user.kokoro-menubar` come back automatically.
- [ ] After 24 h of normal use, RSS memory stays stable and temp audio files are cleaned up.
- [x] Document findings and any decision on `sounddevice` playback or idle model unload (`CHECKLIST.md`).

## Tests
- Manual reliability verification.
