# Story 15.02: `kokoro token` CLI & Installer Setup

## Story
As a user, I want an easy command to print or rotate my API token so I can paste it into the Chrome extension.

## Scope / Technical Notes
- Files: [`deploy/kokoro`](../../../../deploy/kokoro), [`deploy/install.sh`](../../../../deploy/install.sh)
- Ensure `install.sh` creates `~/.kokoro-tts/token` (`0600`) if missing.
- Add `kokoro token` and `kokoro token --rotate` (regenerates and restarts service).

## Acceptance Criteria
- [x] Token file always has `0600` permissions.
- [x] `kokoro token` prints the token cleanly.
- [x] `kokoro token --rotate` invalidates the old token immediately after restart.

## Tests
- Manual shell verification.
