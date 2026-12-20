# Story 16.04: Clean-Path Verification Checklist

## Story
As a developer, I want to verify the built `.dmg` runs reliably outside the repo directory.

## Scope / Technical Notes
- Drag `KokoroVoice.app` to `/Applications` and test end-to-end.

## Acceptance Criteria
- [x] Opens from `/Applications` without Python or `uv` on `PATH`.
- [x] Model loads, menu bar icon appears, TTS speaks (including **Speak selection** via **Device Control and Data Access** / Accessibility), and Quit cleans up processes.

## Tests
- Manual verification.
