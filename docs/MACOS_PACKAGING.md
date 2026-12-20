# Packaging `kokoro-voice` as a Drag-and-Drop macOS `.app` (Embedded Python)

This guide explains how to package `kokoro-voice`—including Python, PyTorch, `spaCy`, `kokoro`, and the menu bar UI—into a single `KokoroVoice.app` bundle that users can drag into `/Applications` without installing Python or `uv`.

---

## Why Bundle a Relocatable Python Instead of Using PyInstaller / `py2app`?

Freezer tools (`PyInstaller`, `py2app`, `cx_Freeze`) scan imports and repackage shared libraries. On an ML stack like `torch` + `spacy` + `en-core-web-sm` + `kokoro` + `misaki` + `soundfile`, freezers frequently miss dynamic imports, data files, and `.dylib` dependencies.

Because this project already uses `uv`, it already relies on Astral’s **`python-build-standalone`**, which is a self-contained, relocatable Python distribution. Embedding `python-build-standalone` + a `.venv` directly inside `KokoroVoice.app/Contents/Resources/` lets `torch`, `spacy`, and `kokoro` run from a normal `site-packages` directory with no freezer surprises.

---

## 1. Target `.app` Bundle Layout

```text
KokoroVoice.app/
└── Contents/
    ├── Info.plist                     # Bundle metadata + LSUIElement = true (menu-bar only)
    ├── MacOS/
    │   └── KokoroVoice                # Tiny compiled launcher binary (Swift or C)
    └── Resources/
        ├── python/                    # Relocatable python-build-standalone (3.12)
        ├── venv/                      # Installed packages (kokoro, torch, spacy, rumps, etc.)
        ├── app/
        │   ├── server.py
        │   ├── kokoro_client.py
        │   ├── menubar.py             # Updated to manage server.py as a subprocess
        │   ├── speak_hook.py
        │   └── plugin/                # Copy of deploy/plugin/
        └── hf_cache/                  # (Optional) Pre-downloaded Kokoro-82M weights
```

> **Why a compiled launcher in `Contents/MacOS/KokoroVoice`?**
> Using a tiny compiled Mach-O binary (a 15-line Swift or C `execv` wrapper) instead of a `#!/bin/bash` script avoids macOS Gatekeeper, TCC permission, and `LSUIElement` quirks.

---

## 2. Required Code Changes in This Repo

### A. Merge `server.py` and `menubar.py` into One Lifecycle (Subprocess Pattern)

Currently, `deploy/install.sh` registers two separate `launchd` agents (`com.user.kokoro-tts` and `com.user.kokoro-menubar`). In a drag-and-drop `.app`, `menubar.py` should own `server.py` as a managed child subprocess:

1. **Start the service on app launch**:
   - In `KokoroBar.__init__` (in `menubar.py`), spawn `server.py` using the same Python interpreter (`sys.executable`):
     ```python
     self.server_proc = subprocess.Popen(
         [sys.executable, "server.py"],
         cwd=APP_DIR,
         stdout=log_file,
         stderr=log_file,
         env=server_env,
     )
     ```
   - Redirect stdout/stderr to `~/Library/Logs/KokoroVoice.log` so startup errors and model loading logs are easy to inspect.
   - Keep `menubar.py`'s existing polling loop (`rumps.Timer`), which already handles `"Service not running"` gracefully while the model takes ~10 seconds to load.

2. **Replace `launchctl` in `restart()`**:
   - Currently `menubar.py` calls `launchctl kickstart -k gui/<uid>/com.user.kokoro-tts`.
   - Change `restart()` to terminate `self.server_proc` (wait briefly, `kill()` if needed) and spawn a fresh one.

3. **Clean shutdown on Quit**:
   - Ensure quitting from the menu bar terminates `self.server_proc` (via a custom `Quit` menu item calling `stop_server()` + `rumps.quit_application()`, plus an `atexit` / `SIGTERM` handler) so no orphaned server process is left behind (a leftover socket file is harmless: the next start removes it if nothing answers).

### B. Handle Model Weights (`hexgrad/Kokoro-82M`)

Right now `deploy/install.sh` pre-downloads `hexgrad/Kokoro-82M` into the user's Hugging Face cache. For a `.app`, pick one of two strategies:

- **Offline bundle (larger `.dmg`, zero first-run wait):**
  Pre-download the model into `Contents/Resources/hf_cache` during the build, and pass `HF_HOME=<Resources>/hf_cache` and `HF_HUB_OFFLINE=1` in `server_env`.
- **First-launch download (smaller `.dmg`, needs internet once):**
  Set `HF_HOME=~/Library/Application Support/KokoroVoice/hf_cache` in `server_env` so `kokoro` downloads and caches the weights on first launch.

### C. Self-Contained Antigravity Plugin Setup

Currently `deploy/install.sh` copies `deploy/plugin/` into `~/.gemini/config/plugins/kokoro-voice/` and replaces `__HOME__` in `hooks.json`.

- Move that logic into a helper in `menubar.py` (e.g., an **"Install Antigravity Plugin"** menu item, or automatic check on first launch).
- Ensure `hooks.json` points `speak_hook.py` to `/usr/bin/python3` (if `speak_hook.py` uses only the Python standard library) or to `/Applications/KokoroVoice.app/Contents/Resources/venv/bin/python3`.

### D. Optional "Launch at Login"

Without `launchd` plists, users can still enable auto-start via **System Settings -> General -> Login Items**, or you can add a menu toggle that writes/removes a single `~/Library/LaunchAgents/com.user.kokoro-voice.plist` pointing to `/Applications/KokoroVoice.app/Contents/MacOS/KokoroVoice`.

---

## 3. Building the Relocatable `.app` (Step-by-Step)

The most important detail when bundling a `.venv` is **making sure no symlinks or `pyvenv.cfg` paths point outside the `.app` bundle** to your build machine's `/Users/<you>/.local/share/uv/...` directory.

1. **Stage the bundle skeleton**:
   Create `KokoroVoice.app/Contents/{MacOS,Resources/app}`. Copy `server.py`, `menubar.py`, `speak_hook.py`, and `deploy/plugin` into `Contents/Resources/app`.

2. **Place `python-build-standalone` inside `Contents/Resources/python/`**:
   Download the macOS `arm64` (or `x86_64`) `install_only` tarball from Astral's `python-build-standalone` releases and extract it into `Contents/Resources/python/`.

3. **Create a relocatable `.venv` inside `Contents/Resources/venv/`**:
   - Create the venv using `Contents/Resources/python/bin/python3` (e.g. `uv venv --relocatable --python Contents/Resources/python/bin/python3 Contents/Resources/venv`).
   - Install dependencies from `pyproject.toml` / `uv.lock` into `Contents/Resources/venv`.
   - **Verify relocatability**: Check `Contents/Resources/venv/bin/python3` (it should be a relative symlink like `../../python/bin/python3` or a copied binary, *not* an absolute `/Users/...` path) and check `Contents/Resources/venv/pyvenv.cfg` for any absolute paths.

4. **Compile the `Contents/MacOS/KokoroVoice` launcher**:
   A minimal C launcher (~15 lines) resolves its own executable path (`_NSGetExecutablePath`), computes `../Resources/venv/bin/python3` and `../Resources/app/menubar.py`, and calls `execv`.

5. **Add `Contents/Info.plist`**:
   Set `CFBundleExecutable` = `KokoroVoice`, `CFBundleIdentifier`, `CFBundleName`, `LSUIElement` = `true` (hides Dock icon), and `NSHighResolutionCapable` = `true`.

6. **Package as a `.dmg`**:
   Stage `KokoroVoice.app` and a symlink to `/Applications` in a temporary folder, then run:
   ```bash
   hdiutil create -volname "KokoroVoice" -srcfolder ./dmg_stage -ov -format UDZO KokoroVoice.dmg
   ```

---

## 4. What It Takes: Effort, Size, and Gotchas

| Aspect | What to Expect |
| :--- | :--- |
| **Bundle size** | **~1.5–2.5 GB** unzipped (`torch`, `numpy`, `spacy` + `en-core-web-sm`, and model weights if bundled). |
| **CPU architecture** | A build on Apple Silicon (`arm64`) only runs on Apple Silicon Macs. Supporting Intel requires a separate `x86_64` build. |
| **Gatekeeper / Codesigning** | For personal use, ad-hoc signing (`codesign --force --deep --sign - KokoroVoice.app`) works. For public distribution to other Macs without Gatekeeper warnings, you must sign every `.so`/`.dylib` inside `torch`/`spacy`/`numpy` bottom-up with a Developer ID certificate and notarize via `xcrun notarytool`. |
| **Implementation effort** | Small: ~50–100 lines of Python changes in `menubar.py` (subprocess + quit + plugin installer) + a ~100-line build script to assemble the `.app` and `.dmg`. |

---

## 5. Actual Implementation Notes & macOS Gotchas (Epic 16)

1. **MVC package layout**: `deploy/build_app.sh` copies the entire `src/kokoro_voice/` package into `Contents/Resources/app/kokoro_voice/`, `deploy/plugin/` into `Contents/Resources/app/plugin/`, and `extension/` (Chrome MV3 extension) into `Contents/Resources/extension/`.
2. **Embedded `libpython3.12.dylib` launcher (do NOT `execv`)**: Calling `execv(python3, ...)` replaces the process image with `python3`, which clears `NSBundle.mainBundle().bundleIdentifier()` to `None`. On macOS 26 Tahoe this hides the menu bar icon and prevents **System Settings → Menu Bar** and **Device Control and Data Access** from recognizing `KokoroVoice.app`. The C launcher uses `dlopen` on `Contents/Resources/python/lib/libpython3.12.dylib` directly and runs `menubar.KokoroBar().run()` in-process.
3. **Explicit `NSApplicationActivationPolicyAccessory`**: `menubar.py` sets `NSApplicationActivationPolicyAccessory` (`1`) and applies `Contents/Resources/AppIcon.icns` via `setApplicationIconImage_()`.
4. **Strictly relative venv paths**: After `uv venv --relocatable`, `deploy/build_app.sh` re-points `venv/bin/python` to `../../python/bin/python3`, rewrites `pyvenv.cfg` to `home = ../python/bin`, and audits for zero leading `/` paths. The C launcher sets `PYTHONHOME`, `PYTHONPATH` (including `site-packages`), `PYTHONNOUSERSITE=1`, `KOKORO_EMBEDDED=1`, and `KOKORO_RESOURCES_DIR` dynamically via `_NSGetExecutablePath`.
5. **First-launch model weights**: Weights (`hexgrad/Kokoro-82M`) are not bundled in the `.dmg` (~611 MB DMG / ~1.1 GB `.app`); they download on first launch into `~/Library/Application Support/KokoroVoice/hf_cache` (logs in `~/Library/Logs/KokoroVoice.log`).
6. **App icon**: Generated by `deploy/make_icon.py` (`captions.bubble.fill` SF Symbol on a slate-blue rounded squircle) into `deploy/assets/AppIcon.icns` and set via `CFBundleIconFile = AppIcon`.
7. **Permissions (macOS 26 Tahoe)**: **Accessibility** is labeled **Device Control and Data Access** in **System Settings → Privacy & Security**. After any local ad-hoc re-sign, remove the stale **KokoroVoice** entry (`-`) and re-add `/Applications/KokoroVoice.app` (`+`) so macOS refreshes the hash.
8. **Settings → Integrations**: Displays the selectable API token (`~/.kokoro-tts/token`), **Copy Token**, **Rotate Token** (equivalent to `kokoro token --rotate`), **Reveal Chrome Extension Folder**, and **Install Antigravity Plugin**.
