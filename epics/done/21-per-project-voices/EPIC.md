# Epic 21: Per-Project & Per-Browser Voices

- **Status:** Done
- **Priority:** Medium
- **Phase:** 3
- **Roadmap:** [`roadmap/per-project-voices.md`](../../../roadmap/done/per-project-voices.md)
- **Dependencies:** Epic 12 (Per-Source Voices), Epic 15 (Chrome Extension)

## Goal
Allow each open Antigravity project and each Chromium browser (Chrome, Brave, Edge) to speak in its own distinct voice — automatically out of the box for projects, with manual overrides in Settings/CLI and a per-browser voice picker in the extension popup.

## Technical Design
- **Settings (`src/lorikeet/models/settings.py`):**
  - Add `project_voice_auto` (default `True`), `voice_projects` (`dict[str, str]`), and `auto_project_voices` (`dict[str, str]`).
  - Curated `ENGLISH_VOICES_INTERLEAVED` list alternating accents (US/UK) and genders (F/M) for collision-free auto-assignment.
  - `resolve_voice(args, settings, source=None, project=None)` precedence: explicit `args['voice']` → `voice_projects[project]` → `auto_project_voices[project]` (when `project_voice_auto` is True) → `voice_sources[source]` → `settings['voice']` → `DEFAULTS['voice']`.
- **Hook (`src/lorikeet/controllers/speak_hook.py`):**
  - Extract and normalize `project` from `workspacePaths[0]` or `cwd` (ignoring bare `/` and `$HOME`).
  - Scope `reply_hash` by `conversationId`/`project` so concurrent projects don't suppress identical short replies.
- **Server (`src/lorikeet/controllers/server.py`):**
  - Accept `project` in `cmd_reply` and `cmd_speak`, persist auto-assignments, support `project_voice_auto`, `voice_projects`, `auto_project_voices`, and `clear_auto_project_voices` in `cmd_settings_set`.
  - Add authenticated `GET /voices` to the loopback HTTP server.
- **Settings UI & CLI (`src/lorikeet/views/settings_window.py`, `src/lorikeet/controllers/menubar.py`, `deploy/lorikeet`):**
  - New **Projects** tab in `SettingsWindow` with auto-assign toggle, per-project voice dropdown + Preview + Remove, Add Project folder picker, and Reset Auto Voices.
  - CLI `lorikeet project list|voice|clear|auto`.
- **Extension (`extension/`):**
  - Fetch `GET /voices` in popup, store per-browser voice in `chrome.storage.local`, include `voice` in `POST /speak`.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-project-voice-model-hook-server.md) | Project voice model, hook detection & server resolution | `models/settings.py`, `controllers/speak_hook.py`, `controllers/server.py` |
| [02](stories/02-projects-settings-tab-and-cli.md) | Projects tab in Settings UI & CLI commands | `views/settings_window.py`, `controllers/menubar.py`, `deploy/lorikeet` |
| [03](stories/03-extension-per-browser-voice.md) | Per-browser voice selector in Chrome extension & `GET /voices` | `controllers/server.py`, `extension/` |
