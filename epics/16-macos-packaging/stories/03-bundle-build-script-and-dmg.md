# Story 16.03: `.app` & `.dmg` Build Script with Relocatable Python

## Story
As a developer, I want a repeatable build script that packages `KokoroVoice.app` and `KokoroVoice.dmg` with embedded Python and no external symlinks.

## Scope / Technical Notes
- File: `deploy/build_app.sh`
- Stage `python-build-standalone`, relocatable `.venv`, app files, compiled C launcher (`_NSGetExecutablePath` + `execv`), and `Info.plist`.
- Ad-hoc sign (`codesign --force --deep --sign -`) and generate `KokoroVoice.dmg` via `hdiutil`.

## Acceptance Criteria
- [ ] Produces a valid `KokoroVoice.app` and `KokoroVoice.dmg`.
- [ ] Contains zero hardcoded `/Users/...` paths inside the venv.

## Tests
- Build run + symlink/cfg audit script.
