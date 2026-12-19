# Story 12.02: Pass `source` Tags from Clients

## Story
As a developer, I want each speech origin to identify itself so per-source voice overrides work automatically.

## Scope / Technical Notes
- Files: [`speak_hook.py`](../../../../speak_hook.py), [`menubar.py`](../../../../menubar.py), [`deploy/kokoro`](../../../../deploy/kokoro)
- Pass `source="reply"`, `"selection"`, `"clipboard"`, `"cli"`, or `"extension"`.

## Acceptance Criteria
- [x] Each client sends its `source` field without breaking older servers that ignore extra keys.

## Tests
- Manual check with two different voices configured.
