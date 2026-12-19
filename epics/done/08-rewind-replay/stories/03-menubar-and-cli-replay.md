# Story 08.03: Replay UI in Menu Bar & CLI

## Story
As a user, I want a one-click **Replay last** item, a **Recent replies** submenu, and `kokoro replay [n]` / `kokoro history` commands.

## Scope / Technical Notes
- Files: [`menubar.py`](../../../menubar.py), [`deploy/kokoro`](../../../deploy/kokoro)
- Refresh **Recent replies** submenu lazily or on poll.

## Acceptance Criteria
- [x] `kokoro history` prints numbered previews of recent replies.
- [x] `kokoro replay` replays the most recent; `kokoro replay 2` replays the 2nd most recent.
- [x] Menu bar **Replay last** works immediately.

## Tests
- Manual smoke check.
