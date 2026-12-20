# Roadmap

Feature ideas and planned work for this application. Add one Markdown file per feature (e.g., `feature-name.md`).

## Suggested template

```markdown
# Feature Name

- **Status:** Idea | Planned | In Progress | Done
- **Priority:** High | Medium | Low

## Problem / Goal
Why this feature is worth building.

## Proposal
High-level approach, UX, or technical notes.

## Open Questions
Anything still to decide.
```

## Features

See [PRIORITY.md](PRIORITY.md) for the phased implementation order.

### Speech Quality & Context
- [Smarter Whole-Reply Filtering](smart-whole-reply-filtering.md) — Collapse noisy code blocks, stack traces, JSON blobs, long paths, and URLs in whole-reply mode.
- [CJK (Chinese & Japanese) Text Handling & Voices](cjk-language-support.md) — Stop English pipelines from repeating *"Chinese character"* on CJK text, and optionally auto-switch to Kokoro's Japanese (`j`) and Chinese (`z`) pipelines.

### Export, Integrations & Packaging
- [Save Spoken Text / Selection as MP3](save-to-mp3.md) — Export a highlighted passage or reply as an MP3 using the existing audiobook pipeline.
- [Chrome Extension: Progressive Auto-Scroll](chrome-extension-auto-scroll.md) — Scroll as Kokoro reads on lazy-loaded/infinite-scroll pages (e.g., Reddit threads) with dedup and queue backpressure.

## Related docs

Full reference plans and guides in [`docs/`](../docs/):
- [`docs/PLAN.md`](../docs/PLAN.md)
- [`docs/CHROME_EXTENSION_PLAN.md`](../docs/CHROME_EXTENSION_PLAN.md)
- [`docs/MACOS_PACKAGING.md`](../docs/MACOS_PACKAGING.md)
