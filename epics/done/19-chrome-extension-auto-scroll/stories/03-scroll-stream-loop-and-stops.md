# Story 19.03: Implement Scroll-and-Wait Streaming Loop with Stop Rails

## Story
As a user, I want the extension to scroll down automatically as Kokoro finishes queued audio, wait for new items to render, and stop reliably when the thread ends or I stop playback.

## Scope / Technical Notes
- File: [`extension/background.js`](../../../extension/background.js) (plus injected scroll/observer helper in [`extension/extract.js`](../../../extension/extract.js))
- Track per-tab auto-scroll session state (`seenIds`, `stopEpoch`, `idleScrolls`, `itemsSent`, `cancelled`).
- Loop:
  1. Extract new `{id, text}` items not in `seenIds`; send them to `POST /speak` and record IDs.
  2. Poll `GET /health` to check `stop_epoch`, `muted`, and `queue_depth`.
  3. Only scroll down when `queue_depth` drops below the low-water threshold (e.g., `<= 2`).
  4. After scrolling, wait via `MutationObserver` + short debounce for new DOM nodes.
- Stop conditions:
  - `N` consecutive scroll attempts yield no new items (end of page).
  - `stop_epoch` changes or `muted === true`.
  - Max items / max scroll steps reached.
  - Tab closes, navigates away, or user clicks **Stop Reading**.

## Acceptance Criteria
- [x] Extension never queues hundreds of unseen comments ahead of playback.
- [x] Clicking Stop or Mute on the Mac menu bar cancels the scroll loop on the next poll.
- [x] Closing/navigating the tab cleans up the session cleanly.
- [x] Reaching the end of the thread stops after `N` idle attempts without spinning forever.

## Tests
- Manual verification on a long Reddit thread checking both normal completion and mid-stream cancellation.
