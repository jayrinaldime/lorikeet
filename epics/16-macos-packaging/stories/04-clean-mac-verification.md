# Story 16.04: Clean-Path Verification Checklist

## Story
As a developer, I want to verify the built `.dmg` runs reliably outside the repo directory.

## Scope / Technical Notes
- Drag `KokoroVoice.app` to `/Applications` and test end-to-end.

## Acceptance Criteria
- [ ] Opens from `/Applications` without Python or `uv` on `PATH`.
- [ ] Model loads, menu bar icon appears, TTS speaks, and Quit cleans up processes.

## Tests
- Manual verification.
