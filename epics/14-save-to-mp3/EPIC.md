# Epic 14: Save Spoken Text / Selection as MP3

- **Status:** Idea
- **Priority:** Low
- **Phase:** 3
- **Roadmap:** [`roadmap/save-to-mp3.md`](../../roadmap/save-to-mp3.md)
- **Dependencies:** [Epic 04: Custom Pronunciation Dictionary](../04-pronunciation-dictionary/EPIC.md) (optional)

## Goal
Export any text, clipboard content, or last reply to an **MP3 file** using the existing Kokoro + MP3 encoding pipeline from `epub2audio.py` / `pdf2audio.py`.

## Technical Design
- Reuse existing MP3 encoding helper (ffmpeg/lame) rather than duplicating logic.
- Add a `save` socket command (or CLI script using the warm server) outputting to a configurable folder (default `~/Downloads/` or `~/Music/Kokoro/`) with a sanitized timestamped filename.
- Expose `kokoro save "text"`, `kokoro save --clipboard`, and optional **Save last reply as MP3** in [`menubar.py`](../../menubar.py).

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-mp3-export-helper.md) | Reusable text-to-MP3 export helper | `server.py` (or `audio_export.py`) |
| [02](stories/02-cli-and-menubar-save.md) | Add `kokoro save` CLI and menu bar export option | `deploy/kokoro`, `menubar.py` |

## Testing Plan
- **Automated (`pytest`):** Output filename sanitization; mocked synthesis writes MP3 to `tmp_path` directory.
- **Manual smoke checklist:** Run `kokoro save --clipboard`, verify playable MP3 appears in output folder.
