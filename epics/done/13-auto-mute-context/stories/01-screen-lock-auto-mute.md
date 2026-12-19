# Story 13.01: Auto-Mute on Screen Lock / Unlock

## Story
As a user, I want Kokoro to stop talking when I lock my Mac and stay silent until I unlock it.

## Scope / Technical Notes
- Files: `context_mute.py`, [`menubar.py`](../../../../menubar.py)
- Subscribe to `com.apple.screenIsLocked` and `com.apple.screenIsUnlocked`.
- Keep manual mute independent from auto-mute.

## Acceptance Criteria
- [x] Locking the screen immediately stops playback and suppresses new TTS.
- [x] Unlocking restores playback only if the user didn't manually mute.

## Tests
- Manual lock/unlock smoke check + unit test for effective mute combiner.
