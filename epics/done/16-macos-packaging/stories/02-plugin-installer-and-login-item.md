# Story 16.02: Self-Contained Plugin Installer & Login Item Toggle

## Story
As a user, I want to install the Antigravity plugin and toggle Launch at Login directly from the menu bar app.

## Scope / Technical Notes
- File: [`src/kokoro_voice/controllers/menubar.py`](../../../../src/kokoro_voice/controllers/menubar.py), [`src/kokoro_voice/controllers/app_runtime.py`](../../../../src/kokoro_voice/controllers/app_runtime.py)
- Port the plugin copy / `__HOME__` substitution logic from `deploy/install.sh` into a menu bar helper (pointing `hooks.json` at the bundled Python and `app_dir` in embedded mode).
- Add **Reveal Chrome Extension Folder** and **Copy API Token** menu items under **Integrations** so users can load `Contents/Resources/extension/` in Chrome and pair it with `~/.kokoro-tts/token`.
- Add optional Login Item toggle writing/removing a single LaunchAgent plist pointing to `/Applications/KokoroVoice.app/Contents/MacOS/KokoroVoice`.

## Acceptance Criteria
- [x] **Install Antigravity Plugin** installs `kokoro-voice` cleanly into `~/.gemini/config/plugins/kokoro-voice/`.
- [x] Login Item toggle cleanly enables and disables auto-start at login.

## Tests
- Manual check in menu bar.
