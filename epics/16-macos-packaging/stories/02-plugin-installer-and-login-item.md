# Story 16.02: Self-Contained Plugin Installer & Login Item Toggle

## Story
As a user, I want to install the Antigravity plugin and toggle Launch at Login directly from the menu bar app.

## Scope / Technical Notes
- File: [`menubar.py`](../../../menubar.py)
- Port the plugin copy / `__HOME__` substitution logic from `deploy/install.sh` into a menu bar helper.
- Add optional Login Item toggle writing/removing a single LaunchAgent plist pointing to `/Applications/KokoroVoice.app/Contents/MacOS/KokoroVoice`.

## Acceptance Criteria
- [ ] **Install Antigravity Plugin** installs `kokoro-voice` cleanly into `~/.gemini/config/plugins/kokoro-voice/`.
- [ ] Login Item toggle cleanly enables and disables auto-start at login.

## Tests
- Manual check in menu bar.
