# Per-Project & Per-Browser Voices

## Problem
When working across multiple open Antigravity projects (and multiple Chromium browsers such as Chrome, Brave, and Edge) simultaneously, every reply and web page speaks in the same voice — making it hard to tell by ear *which* project or browser is talking.

## Solution
1. **Per-Project Voices (Antigravity):**
   - Extract the normalized workspace path (`workspacePaths[0]` → `cwd`) in `speak_hook.py` and pass `project` to `server.py`.
   - Store centralized settings in `~/.lorikeet/settings.json`:
     - `project_voice_auto` (default `true`): automatically assign a distinct high-contrast English voice (interleaved across accents & genders) to each project on first sight, persisted in `auto_project_voices`.
     - `voice_projects`: manual per-project overrides (`path -> voice`).
   - Add a **Projects** tab in the native Settings window and `lorikeet project ...` CLI commands.
2. **Per-Browser Voices (Chrome / Brave / Edge Extension):**
   - Expose authenticated `GET /voices` on the loopback HTTP API.
   - Add a **Voice** dropdown + **Preview** button in the extension popup, stored in each browser's isolated `chrome.storage.local`, and sent as `voice` on `POST /speak`.
