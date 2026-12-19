# Epic 09: Smarter Whole-Reply Filtering

- **Status:** Idea
- **Priority:** Medium
- **Phase:** 2
- **Roadmap:** [`roadmap/smart-whole-reply-filtering.md`](../../roadmap/smart-whole-reply-filtering.md)
- **Dependencies:** [Epic 04: Custom Pronunciation Dictionary](../04-pronunciation-dictionary/EPIC.md) (shared ordering in `clean_text`)

## Goal
Make **Whole reply** mode pleasant to listen to by collapsing noisy technical content—long fenced code blocks, stack traces, raw JSON blobs, long file paths, and bare URLs—into brief spoken cues (or silence).

## Technical Design
- Extend `clean_text()` in [`server.py`](../../server.py) with toggleable filters configured in `~/.kokoro-tts/settings.json` (e.g., `filters: {"code_blocks": true, "stack_traces": true, "json_blobs": true, "shorten_paths": true, "shorten_urls": true}`).
- Apply structural filters **before** pronunciation dictionary replacements so skipped code blocks aren't processed unnecessarily.
- Handle Markdown links `[label](url)` by keeping `label`, and bare URLs by speaking just the domain (e.g., `github.com`).

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-collapse-code-logs-and-json.md) | Collapse long code blocks, stack traces, and JSON blobs | `server.py` |
| [02](stories/02-shorten-paths-and-urls.md) | Shorten long file paths and bare URLs | `server.py` |
| [03](stories/03-filter-toggles-and-tests.md) | Add settings toggles and parameterized unit tests | `server.py`, `tests/` |

## Testing Plan
- **Automated (`pytest`):** Multi-line code block collapsed, short inline code kept, tracebacks/JSON collapsed, long path reduced to basename, bare URL reduced to domain, toggles disable each filter cleanly.
