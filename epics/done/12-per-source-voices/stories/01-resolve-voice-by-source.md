# Story 12.01: Add `voice_sources` Setting & Resolution in `server.py`

## Story
As a user, I want to configure different voices per source in `settings.json` while falling back cleanly to my default voice.

## Scope / Technical Notes
- File: [`server.py`](../../../../server.py)
- Add `resolve_voice(args, settings, source)`.
- Validate values against `ALL_VOICES`.

## Acceptance Criteria
- [x] Explicit valid `voice` arg takes highest precedence.
- [x] Otherwise uses `voice_sources[source]` if configured and valid.
- [x] Falls back to default `voice` if unset or unknown.

## Tests
- Unit tests in `tests/test_server_units.py`.
