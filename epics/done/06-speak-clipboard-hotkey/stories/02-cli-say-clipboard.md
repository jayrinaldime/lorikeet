# Story 06.02: Add `kokoro say --clipboard` CLI Support

## Story
As a terminal user, I want to speak my clipboard directly from the shell with `kokoro say --clipboard`.

## Scope / Technical Notes
- File: [`deploy/kokoro`](../../../../deploy/kokoro)
- When `$2` is `--clipboard` (or `-c`), read text from `pbpaste` and send via `kc say`.

## Acceptance Criteria
- [x] `kokoro say --clipboard` speaks plain text from clipboard.
- [x] Empty clipboard exits cleanly without queueing empty text.

## Tests
- Manual shell check (`echo "hello" | pbcopy && kokoro say --clipboard`).
