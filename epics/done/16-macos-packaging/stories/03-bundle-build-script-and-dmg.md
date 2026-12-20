# Story 16.03: `.app` & `.dmg` Build Script with Relocatable Python

## Story
As a developer, I want a repeatable build script that packages `KokoroVoice.app` and `KokoroVoice.dmg` with embedded Python and no external symlinks.

## Scope / Technical Notes
- File: [`deploy/build_app.sh`](../../../../deploy/build_app.sh)
- Stage `python-build-standalone`, relocatable `.venv`, `src/kokoro_voice/`, `deploy/plugin/`, `extension/`, compiled C launcher (`_NSGetExecutablePath` + `execv`), and `Info.plist`.
- Ad-hoc sign (`codesign --force --deep --sign -`) and generate `KokoroVoice.dmg` via `hdiutil`.

## Acceptance Criteria
- [x] Build script written to produce `KokoroVoice.app` and `KokoroVoice.dmg` with first-launch model download (no pre-bundled `hf_cache`).
- [x] Includes automated audit verifying zero hardcoded `/Users/...` paths inside `pyvenv.cfg` or `bin/python3` symlinks.

## Tests
- Build run + symlink/cfg audit script.
