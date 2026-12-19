# Story 05.03: Menu Bar Queue Depth Badge & Skip Queued Item

## Story
As a user, I want to see at a glance when multiple chunks are queued and clear the backlog in one click.

## Scope / Technical Notes
- File: [`menubar.py`](../../../menubar.py)
- Display queue count (e.g., compact numeric title next to the icon) when `pending_chunks + ready_audio > 0`, hidden when idle.
- Add **Skip queued** menu item calling `clear_queue`.

## Acceptance Criteria
- [x] Badge/count appears when items are queued and clears when idle.
- [x] **Skip queued** invokes `clear_queue` without interrupting the current sentence.

## Tests
- Manual check during a multi-chunk reply.
