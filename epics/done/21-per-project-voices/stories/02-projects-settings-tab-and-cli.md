# Story 02: Projects Tab in Settings UI & CLI Commands

## Acceptance Criteria
- [x] `SettingsWindow` includes a **Projects** tab with auto-assign toggle, scrollable list of pinned/auto-assigned projects with voice popup, Preview, and Remove buttons, plus Add Project… folder picker and Reset Auto Voices.
- [x] `menubar.py` wires project voice state and callbacks to `SettingsWindow` and shows project labels in Recent replies when present.
- [x] `deploy/lorikeet` supports `project list`, `project voice [path] <voice>`, `project clear [path]`, and `project auto on|off`.
