# Epic 19: Chrome Extension — Progressive Auto-Scroll

- **Status:** Done
- **Priority:** Medium
- **Phase:** 3
- **Roadmap:** [`roadmap/done/chrome-extension-auto-scroll.md`](../../../roadmap/done/chrome-extension-auto-scroll.md)
- **Dependencies:** [Epic 15: Chrome Extension](../15-chrome-extension/EPIC.md)

## Goal
Allow the Chrome extension to read full infinite-scroll / lazy-loaded pages — such as Reddit threads (`r/AskAChinese`) — by scrolling down progressively as Kokoro reads, capturing newly loaded comments without duplicates, **highlighting the currently spoken sentence in the browser via the CSS Custom Highlight API**, and stopping cleanly when the thread ends or playback is stopped.

## Technical Design
- **Server status (`src/kokoro_voice/controllers/server.py`):**
  - Extend `GET /health` with lightweight playback state (`queue_depth`, `playing`, `stop_epoch`) so the extension can apply backpressure and detect manual Stop/Mute actions immediately.
- **Incremental extractor (`extension/extract.js`):**
  - Add an incremental block extractor returning `{id, text}` items (Reddit-aware `<shreddit-post>` / `<shreddit-comment>` path using `thingid`, plus a generic DOM fallback).
  - Deduplicate against a per-session `Set` of seen IDs (or normalized text fingerprints) so scrolling never re-reads already-queued content.
- **Scroll & stream loop (`extension/background.js` / content script):**
  - Run an opt-in loop that checks `GET /health`, scrolls down only when `queue_depth` is below a low-water threshold, waits for new DOM nodes via `MutationObserver` + debounce, and sends new items to `POST /speak`.
  - Stop on: `N` consecutive scrolls with no new items, `stop_epoch` change / muted state, tab navigation/close, max items/scroll steps cap, or explicit **Stop Reading** action.
- **Popup UI (`extension/popup.html`, `extension/popup.js`):**
  - Add an **Auto-scroll to load more** checkbox (off by default) and a **Stop Reading** button showing active scroll state.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-health-status-and-backpressure.md) | Expose queue depth and stop epoch on `GET /health` | `src/kokoro_voice/controllers/server.py` |
| [02](stories/02-incremental-extractor-and-dedup.md) | Add incremental block extraction and deduplication | `extension/extract.js` |
| [03](stories/03-scroll-stream-loop-and-stops.md) | Implement scroll-and-wait streaming loop with stop rails | `extension/background.js` |
| [04](stories/04-popup-controls-and-tests.md) | Add popup auto-scroll controls and tests | `extension/popup.html`, `extension/popup.js`, `tests/` |

## Testing Plan
- **Automated (`pytest`):** Unit/integration tests for `GET /health` returning `queue_depth`, `playing`, and `stop_epoch` (incrementing on `stop`/mute).
- **Manual Chrome smoke check:** Open a long Reddit thread (e.g., `r/AskAChinese`), enable **Auto-scroll to load more**, click **Read Page**, verify comments load & speak without duplicates, and verify stopping via either the popup or menu bar halts scrolling immediately.
