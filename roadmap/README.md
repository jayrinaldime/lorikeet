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
- [Expanded Playback Speed Range (0.25× – 3×)](expanded-speed-range.md) — Add slower presets (`0.25×`, `0.5×`, `0.75×`) for language learning (e.g., Japanese) and faster presets (`2.5×`, `3×`), updating speed bounds and Settings layout.

### Export, Integrations & Packaging
- [Save Spoken Text / Selection as MP3](save-to-mp3.md) — Export a highlighted passage or reply as an MP3 using the existing audiobook pipeline.

## Related docs

Full reference plans and guides in [`docs/`](../docs/):
- [`docs/PLAN.md`](../docs/PLAN.md)
- [`docs/CHROME_EXTENSION_PLAN.md`](../docs/CHROME_EXTENSION_PLAN.md)
- [`docs/MACOS_PACKAGING.md`](../docs/MACOS_PACKAGING.md)
