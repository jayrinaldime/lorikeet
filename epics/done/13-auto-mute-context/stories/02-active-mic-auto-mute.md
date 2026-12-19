# Story 13.02: Auto-Mute When Microphone Is Active

## Story
As a user, I want Kokoro to automatically stay silent while I'm on a Zoom, Meet, or Teams call.

## Scope / Technical Notes
- File: `context_mute.py`
- Detect active audio input usage cleanly and toggle the `"mic"` auto-mute reason.

## Acceptance Criteria
- [x] Suppresses TTS while an app is actively recording from the mic.
- [x] Clears `"mic"` auto-mute once the call ends (without overriding manual mute).

## Tests
- Manual check during a test call / voice memo recording.
