# Smarter Whole-Reply Filtering

- **Status:** Idea
- **Priority:** Medium

## Problem / Goal
In **Whole reply** mode, `clean_text()` still tries to read noisy technical content—long stack traces, JSON blobs, file paths, or repetitive command logs—which sounds terrible when spoken aloud.

## Proposal
Improve `clean_text()` in [`server.py`](../server.py) with configurable filters for noisy content:
- **Code blocks:** Replace fenced code blocks over a threshold (e.g., > 3 lines) with a short cue like *"code block omitted"* (or keep them skipped silently).
- **Stack traces / JSON / logs:** Detect dense tracebacks or raw JSON payloads and collapse them to a brief summary cue.
- **File paths & URLs:** Shorten `/very/long/path/to/file.py` to just `file.py` and replace bare URLs with the domain name (or *"link"*).
- Make these behaviors toggleable in `~/.kokoro-tts/settings.json` so users who want verbatim reading can turn them off.

## Open Questions
- Should omitted blocks say a short cue (e.g. *"code block skipped"*) or be completely silent?
- Should this apply only to `reply` (LLM output) or also to manually triggered `speak` calls?
