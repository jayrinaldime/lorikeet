# Chrome Extension: Progressive Auto-Scroll for Lazy-Loaded Pages

- **Status:** Idea
- **Priority:** Medium

## Problem / Goal
On infinite-scroll and lazy-loaded pages — such as Reddit threads (e.g., [this `r/AskAChinese` thread](https://www.reddit.com/r/AskAChinese/comments/1yol15f/is_it_true_that_simu_liu_is_considered_ugly_in/)) — only the first 1–2 screens of comments are present in the DOM on initial load. Because [`extension/extract.js`](../extension/extract.js) takes a single DOM snapshot and [`extension/background.js`](../extension/background.js) sends it in one `POST /speak` call, anything loaded later on scroll is never read aloud.

## Proposal
Add an opt-in **Auto-scroll & stream** mode to the Chrome extension so it progressively scrolls down as Kokoro reads, capturing and queuing newly loaded comments without duplicates:

1. **Incremental extraction & deduplication (`extension/extract.js`)**
   - Extract logical content blocks (with a Reddit-aware path for `<shreddit-post>` / `<shreddit-comment>` and a generic DOM fallback).
   - Track already-sent items (by stable element ID / `thingid` or normalized text fingerprint) so nothing is read twice across scroll batches.

2. **Backpressure via `GET /health` (`src/kokoro_voice/controllers/server.py`)**
   - Extend `GET /health` with lightweight playback status (`queue_depth`, `playing`, and a stop/generation counter).
   - Only scroll down to load the next batch when the queue drops below a low-water threshold (e.g., 1–2 chunks remaining), avoiding runaway pre-scrolling or queuing hundreds of comments ahead.

3. **Scroll & wait loop (`extension/background.js` / content script)**
   - Scroll down (`window.scrollBy` / scroll to bottom), wait with a `MutationObserver` + short debounce for lazy-loaded nodes to render, then enqueue only newly appeared items via `POST /speak`.
   - Stop automatically when:
     - No new content loads after `N` consecutive scroll attempts (end of thread).
     - The user hits Stop/Mute (detected via `/health` stop/generation change).
     - The tab navigates away, closes, or the user toggles Stop in the popup.
   - Optional cap on max comments / scroll steps per session.

4. **Popup toggle (`extension/popup.html`, `extension/popup.js`)**
   - Add an **Auto-scroll to load more** checkbox (off by default for normal static articles) and a **Stop Reading** button to cancel an active scroll-stream loop.

## Open Questions
- **Explicit "View more comments" / "X more replies" buttons:** Should auto-clicking those be included in the initial version (as a separate toggle) or deferred to a follow-up?
- **Default cap:** What max comments / scroll steps limit makes the most sense for long threads (e.g., 100 comments)?
- **Per-site toggle:** Remember auto-scroll preference globally, or per domain (e.g., auto-enable on `reddit.com`)?
