# Story 04.04: Add `kokoro pronounce` CLI Helper & Audiobook Flags

## Story
As a user, I want to quickly enable/disable words from the CLI and bypass or swap the dictionary for a specific book conversion.

## Scope / Technical Notes
- Files: [`deploy/kokoro`](../../../../deploy/kokoro), [`epub2audio.py`](../../../../epub2audio.py), [`pdf2audio.py`](../../../../pdf2audio.py)
- Add `kokoro pronounce enable <word>`, `kokoro pronounce disable <word>`, and `kokoro pronounce edit` (opens YAML in `$EDITOR` / default editor).
- Add `--no-pronunciations` and `--pronunciations <path>` flags to `epub2audio.py` and `pdf2audio.py`.

## Acceptance Criteria
- [x] `kokoro pronounce disable kubectl` sets `enabled: false` in `~/.kokoro-tts/pronunciations.yaml` without deleting comments/other entries (or preserves clean YAML).
- [x] `epub2audio.py --no-pronunciations ...` skips all dictionary/rule replacements.
- [x] `pdf2audio.py --pronunciations custom.yaml ...` uses the specified file.

## Tests
- CLI unit tests with `tmp_path` YAML file.
