# Epic 16: macOS Drag-and-Drop `.app` / `.dmg` Packaging

- **Status:** Done
- **Priority:** Low
- **Phase:** 3
- **Roadmap:** [`roadmap/done/macos-packaging.md`](../../../roadmap/done/macos-packaging.md)
- **Full Guide:** [`docs/MACOS_PACKAGING.md`](../../../docs/MACOS_PACKAGING.md)
- **Dependencies:** Core features settled (best done last)

## Goal
Package `kokoro-voice` into a self-contained `KokoroVoice.app` / `.dmg` bundle using an embedded relocatable Python (`python-build-standalone` + `.venv`) so users can drag it into `/Applications` without installing Python or `uv`, and so macOS **Accessibility / Device Control and Data Access permission** for [Epic 03: Speak Selected Text Hotkey](../03-speak-selected-text-hotkey/EPIC.md) is scoped strictly to `KokoroVoice.app` rather than a shared `uv` `python3.12` binary.

## Technical Design
- See [`docs/MACOS_PACKAGING.md`](../../docs/MACOS_PACKAGING.md) for the complete layout and build guide:
  - Single lifecycle: `menubar.py` owns `server.py` as a managed subprocess (replacing the two `launchd` agents).
  - Compiled C/Swift launcher in `Contents/MacOS/KokoroVoice` (`LSUIElement = true`).
  - Choose offline pre-bundled `hf_cache` vs. first-launch download into `~/Library/Application Support/KokoroVoice/hf_cache`.
  - Self-contained Antigravity plugin installer helper and optional Login Item toggle inside `menubar.py`.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-menubar-managed-server-lifecycle.md) | Manage `server.py` as a child subprocess of `menubar.py` | `menubar.py` |
| [02](stories/02-plugin-installer-and-login-item.md) | Add self-contained Antigravity plugin installer & Login Item toggle | `menubar.py` |
| [03](stories/03-bundle-build-script-and-dmg.md) | Write `.app` + `.dmg` build script with relocatable Python & launcher | `deploy/build_app.sh` |
| [04](stories/04-clean-mac-verification.md) | Verify relocatability, ad-hoc signing, and launch on a clean path | — |

## Testing Plan
- Verify zero absolute `/Users/...` paths remain in `Contents/Resources/venv/pyvenv.cfg` or `bin/python3`.
- Move `KokoroVoice.app` to `/Applications`, launch, verify server starts, hook works, and quitting cleanly terminates `server.py`.
