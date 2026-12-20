# macOS Drag-and-Drop `.app` / `.dmg` Packaging

- **Status:** Planned
- **Priority:** Low

## Problem / Goal
Currently installing requires `uv` and running `./deploy/install.sh`, which sets up two separate `launchd` agents. Packaging as a self-contained `KokoroVoice.app` lets users drag it into `/Applications` without installing Python or `uv`.

It also solves macOS **Accessibility permission scoping** for the [Speak Selected Text Hotkey](done/speak-selection-hotkey.md): currently macOS TCC can only grant Accessibility to the shared `uv` `python3.12` binary (giving every script run with that binary Accessibility access). With a dedicated `KokoroVoice.app` bundle and its own `CFBundleIdentifier`, Accessibility permission is scoped strictly to Kokoro, making the synthetic `Cmd+C` selection hotkey safe to enable.

## Summary
- Embed a relocatable `python-build-standalone` (3.12) + `.venv` inside `KokoroVoice.app/Contents/Resources/` instead of using PyInstaller/`py2app`.
- Have [`menubar.py`](../menubar.py) manage [`server.py`](../server.py) as a child subprocess (replacing the two `launchd` agents).
- Add a small compiled C/Swift launcher in `Contents/MacOS/KokoroVoice`.
- Decide between bundling `hexgrad/Kokoro-82M` weights offline (~1.5–2.5 GB `.dmg`) vs. downloading on first launch.
- Package a self-contained Antigravity plugin installer helper and optional Login Item toggle inside the app.

## Full Guide
See the step-by-step bundle layout and build instructions in [`docs/MACOS_PACKAGING.md`](../docs/MACOS_PACKAGING.md).
