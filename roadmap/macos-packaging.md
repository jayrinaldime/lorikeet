# macOS Drag-and-Drop `.app` / `.dmg` Packaging

- **Status:** Planned
- **Priority:** Low

## Problem / Goal
Currently installing requires `uv` and running `./deploy/install.sh`, which sets up two separate `launchd` agents. Packaging as a self-contained `KokoroVoice.app` lets users drag it into `/Applications` without installing Python or `uv`.

## Summary
- Embed a relocatable `python-build-standalone` (3.12) + `.venv` inside `KokoroVoice.app/Contents/Resources/` instead of using PyInstaller/`py2app`.
- Have [`menubar.py`](../menubar.py) manage [`server.py`](../server.py) as a child subprocess (replacing the two `launchd` agents).
- Add a small compiled C/Swift launcher in `Contents/MacOS/KokoroVoice`.
- Decide between bundling `hexgrad/Kokoro-82M` weights offline (~1.5–2.5 GB `.dmg`) vs. downloading on first launch.
- Package a self-contained Antigravity plugin installer helper and optional Login Item toggle inside the app.

## Full Guide
See the step-by-step bundle layout and build instructions in [`docs/MACOS_PACKAGING.md`](../docs/MACOS_PACKAGING.md).
