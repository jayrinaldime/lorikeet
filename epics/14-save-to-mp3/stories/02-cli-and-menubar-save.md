# Story 14.02: Add `kokoro save` CLI & Menu Bar Export

## Story
As a user, I want to export clipboard text or the last spoken reply to MP3 with one command or click.

## Scope / Technical Notes
- Files: [`deploy/kokoro`](../../../deploy/kokoro), [`menubar.py`](../../../menubar.py)
- Support `kokoro save "text"`, `kokoro save --clipboard`, and optional **Save last reply as MP3** in menu bar.

## Acceptance Criteria
- [ ] Prints or notifies the path of the saved MP3 file.
- [ ] Handles empty input cleanly.

## Tests
- Manual check verifying playable MP3 output.
