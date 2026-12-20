# Story 19.02: Add Incremental Block Extraction and Deduplication

## Story
As a user reading a lazy-loaded Reddit thread, I want newly loaded comments extracted cleanly without repeating the post or any comments that have already been read.

## Scope / Technical Notes
- File: [`extension/extract.js`](../../../extension/extract.js)
- Add an incremental mode (e.g., `__kokoroExtract("incremental")` or helper function) returning an array of `{id, text}` items.
  - **Reddit path:** extract `<shreddit-post>` and `<shreddit-comment>` content, keyed by stable attributes like `thingid` / `id`, stripping noisy action chrome.
  - **Generic fallback:** extract meaningful block elements (`article`, `main`, paragraphs/sections) keyed by a normalized text fingerprint.
- Keep existing `"page"` and `"selection"` modes unchanged for static pages.

## Acceptance Criteria
- [x] Repeated calls after scrolling return only newly loaded items once deduplicated by the caller.
- [x] Static `"page"` and `"selection"` extraction behavior remains unchanged.
- [x] Reddit comment metadata/buttons aren't read noisily where cleanly separable.

## Tests
- Manual verification in Chrome DevTools console on the `r/AskAChinese` Reddit thread (before and after scrolling).
