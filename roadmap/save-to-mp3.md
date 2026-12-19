# Save Spoken Text / Selection as MP3

- **Status:** Idea
- **Priority:** Low

## Problem / Goal
Sometimes you highlight a long article or get a detailed reply you'd like to keep and listen to later on your phone or commute rather than right now.

## Proposal
- Add a `save` socket command (or standalone helper reusing the existing Kokoro + MP3 encoding pipeline from [`epub2audio.py`](../epub2audio.py) / [`pdf2audio.py`](../pdf2audio.py)).
- Expose `kokoro save "text"` / `kokoro save --clipboard` in [`deploy/kokoro`](../deploy/kokoro) and optionally a **Save last reply as MP3** item in [`menubar.py`](../menubar.py).
- Save output files to a configurable directory (e.g., `~/Downloads/` or `~/Music/Kokoro/`) with a clean timestamped or title-based filename.

## Open Questions
- Default output folder and filename format?
- Reuse the same FFmpeg/lame MP3 settings used by `epub2audio.py`?
