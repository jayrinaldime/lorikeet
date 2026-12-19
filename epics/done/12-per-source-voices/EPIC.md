# Epic 12: Per-Source Voices

- **Status:** Done
- **Priority:** Low
- **Phase:** 3
- **Roadmap:** [`roadmap/per-source-voices.md`](../../../roadmap/done/per-source-voices.md)
- **Dependencies:** None

## Goal
Assign different Kokoro voices to different sources (`reply`, `selection`, `clipboard`, `extension`) so you immediately recognize *what* is speaking by ear.

## Technical Design
- Extend `~/.kokoro-tts/settings.json` with optional `voice_sources: {}` map.
- Resolve voice in `server.py` as: explicit valid `args["voice"]` → `s["voice_sources"].get(source)` (if valid) → fallback `s["voice"]`.
- Pass `source="reply"` from `speak_hook.py`, `source="selection"` from Epic 03, `source="clipboard"` from Epic 06, `source="extension"` from Epic 15.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-resolve-voice-by-source.md) | Add `voice_sources` setting and resolution in `server.py` | `server.py`, `tests/` |
| [02](stories/02-pass-source-from-clients.md) | Pass `source` tags from hook, hotkeys, and CLI | `speak_hook.py`, `menubar.py`, `deploy/kokoro` |

## Testing Plan
- **Automated (`pytest`):** Precedence check (`explicit voice > voice_sources[source] > default voice`), invalid voice falls back cleanly.
