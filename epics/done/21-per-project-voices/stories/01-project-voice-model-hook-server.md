# Story 01: Project Voice Model, Hook Detection & Server Resolution

## Acceptance Criteria
- [x] `models/settings.py` defines `project_voice_auto` (default `True`), `voice_projects`, `auto_project_voices`, `ENGLISH_VOICES_INTERLEAVED`, `normalize_project_path()`, and `assign_project_voice()`.
- [x] `resolve_voice()` respects precedence: explicit `args['voice']` → manual `voice_projects[project]` → auto `auto_project_voices[project]` (when enabled) → `voice_sources[source]` → default `voice`.
- [x] `speak_hook.py` extracts normalized project path from `workspacePaths[0]` / `cwd` (ignoring `/` and `$HOME`), passes `project` to `reply`, and scopes duplicate-reply hashing per conversation/project.
- [x] `server.py` auto-assigns and persists voices for unseen projects in `cmd_reply`/`cmd_speak` when `project_voice_auto` is enabled, and supports updating/clearing project voice settings in `cmd_settings_set`.
