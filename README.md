<p align="center">
  <img src="deploy/assets/AppIcon.png" alt="Lorikeet logo" width="128" />
</p>

<h1 align="center">Lorikeet</h1>

<p align="center">
  A local, system-wide text-to-speech application for macOS.
</p>

Read selected text in any app, listen to articles and web pages in your browser, hear replies from coding agents like Antigravity, or convert EPUB/PDF books into audiobooks — all on-device with no cloud, no API key, and no cost.

Currently powered by [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) as its default local engine, designed so the underlying TTS model can be swapped as better local models emerge.

- **System-wide playback** from any macOS app via global hotkeys (selection or clipboard) and the **Speak with Lorikeet** Quick Action Service.
- **Browser integration** through the Manifest V3 Chrome extension (read selections or full web pages aloud with auto-scroll & highlighting).
- **Coding agent integration** (including an **Antigravity** plugin) that speaks either a short summary or the whole reply after each turn.
- **Official Lorikeet menu bar icon** with live queue badge to mute, pause/resume, rewind/replay, and open the tabbed native **Settings…** window.
- **Global macOS hotkeys** (zero Accessibility permissions needed for default shortcuts) + live **Hotkey Recorder UI**.
- **Per-source voices** (`reply`, `selection`, `clipboard`, `cli`, `extension`) and a shared **custom pronunciation dictionary**.
- **English, Japanese & Mandarin Chinese** support (optional `cjk` extras for native Japanese and Mandarin playback).
- **Context auto-mute** for screen lock, active microphone (calls), and Focus / Do Not Disturb without overwriting manual mute.
- **FIFO background queue** that never cuts speech off; audio is generated just-in-time (max 5 files buffered).

macOS only (uses `afplay`, `launchd`, Carbon hotkeys, CoreAudio, and the menu bar).

## Ways to Use Lorikeet

### 1. Any macOS App (Hotkeys & Quick Action)
Speak text from editors, PDFs, Slack, Mail, Terminal, or anywhere else:
- **Speak clipboard** (`⌃⌥V`) — works out of the box with no Accessibility permissions.
- **Speak selection** (`⌃⌥R`) — enabled inside the packaged **`Lorikeet.app`** bundle (grant permission in **System Settings → Privacy & Security → Device Control and Data Access**, or **Accessibility** on older macOS).
- **Speak with Lorikeet** Quick Action — right-click selected text in any app and choose **Services → Speak with Lorikeet**.

### 2. Browser (Chrome Extension)
Read selected text or full web articles aloud directly from Chrome. The service runs a loopback-only HTTP listener on `127.0.0.1:18765` (configurable via `LORIKEET_HTTP_PORT`) secured with a Bearer token stored in `~/.lorikeet/token` (`0600`) and no permissive CORS headers.

1. Open **Lorikeet Settings… → Integrations** and click **Reveal Extension Folder** (or unzip `lorikeet-extension.zip` / select the `extension/` folder from this repo).
2. Open `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, and select that folder.
3. In **Lorikeet Settings… → Integrations**, copy your **API token**. (You can also rotate it right there anytime.)
4. Click the **Lorikeet** extension icon in Chrome, paste the token, and click **Save & check** (status turns **Connected**).
5. Right-click any page or selection and choose **Read selection with Lorikeet** or **Read page with Lorikeet**, or use the toolbar popup. Chrome respects the global mute switch.

See [docs/CHROME_EXTENSION_INSTALL.md](docs/CHROME_EXTENSION_INSTALL.md) for the full Chrome setup and troubleshooting guide.

### 3. Coding Agents (e.g., Antigravity)
Lorikeet includes an **Antigravity** plugin (`lorikeet`) as one example integration — any agent or script can also talk to Lorikeet via the `lorikeet` CLI, Unix socket, or loopback HTTP API.

In Antigravity, the agent is asked (by the plugin's rule) to end replies with a spoken summary:

```
<speak>One to three plain sentences ...</speak>
```

| Mode | What is spoken |
|---|---|
| **Summary only** (default) | The `<speak>` block; if missing, the opening ~300 characters of the reply. |
| **Whole reply** | The entire reply (up to 6,000 characters), markdown cleaned up, followed by the `<speak>` summary. |

The Antigravity hook automatically **skips subagent turns**, **deduplicates consecutive identical replies**, and **exits early when muted**.

### 4. CLI & Scriptable Automation
Use the `lorikeet` command from any shell, hook, shortcut, or agent workflow (see [`lorikeet` Command](#lorikeet-command) below).

### 5. EPUB & PDF Audiobooks
Convert books and documents into per-chapter MP3 audiobooks with optional companion visuals PDFs (see [EPUB to Audiobook CLI](#epub-to-audiobook-cli) and [PDF to Audiobook CLI](#pdf-to-audiobook-cli)).

## Install

### Option 1: macOS App (`Lorikeet.dmg`) — Recommended
**No `uv`, no Python, and no terminal required.** Everything is bundled inside `Lorikeet.app` (model weights download automatically on first launch into `~/Library/Application Support/Lorikeet/hf_cache`, ~400 MB).

1. Download **`Lorikeet.dmg`** from [GitHub Releases](https://github.com/jayrinaldime/lorikeet/releases) (or build it yourself with `deploy/build_app.sh`).
2. Open `Lorikeet.dmg` and drag **Lorikeet.app** into `/Applications`.
3. Launch **Lorikeet** from `/Applications` (or Spotlight).
4. Inside **Settings… → Integrations**, you can copy/rotate the API token, reveal the bundled Chrome `extension/` folder, and install the Antigravity plugin.

### Option 2: Install from Source (Developers)
Requirements: macOS, [uv](https://docs.astral.sh/uv/), internet for the first run (model and voices, ~400 MB).

```bash
./deploy/install.sh
```

This will:
1. Copy the runtime to `~/.local/share/lorikeet/` (own Python 3.12 venv, off any external drive).
2. Download the model and all voices once.
3. Install and start two LaunchAgents: `com.user.lorikeet-tts` (the service) and `com.user.lorikeet-menubar` (the menu bar icon).
4. Install the Antigravity plugin at `~/.gemini/config/plugins/lorikeet/`.
5. Install the **Speak with Lorikeet** Quick Action Service at `~/Library/Services/Speak with Lorikeet.workflow`.
6. Put the `lorikeet` command at `~/.local/bin/lorikeet`.

Re-run `./deploy/install.sh` after editing any file in this repo to redeploy. The model takes ~10 s to load after (re)start.

### Building `Lorikeet.dmg` Yourself
Requires `uv` and Xcode Command Line Tools (`clang`). Outputs `dist/Lorikeet.app`, `dist/Lorikeet.dmg`, and `dist/lorikeet-extension.zip`:

```bash
deploy/build_app.sh
```

See [docs/MACOS_PACKAGING.md](docs/MACOS_PACKAGING.md) for architecture details.

### Optional: Japanese & Mandarin Chinese (CJK)

Enable native Japanese (`j`) and Mandarin Chinese (`z`) playback **directly from Settings — no terminal required** (otherwise Lorikeet falls back to speaking `"Japanese text"` / `"Chinese text"` once per span, or skips them in `skip` mode):

1. Open **Lorikeet Settings… → General**.
2. Click **Install Japanese Dictionary…** (shown only when not yet installed).
3. Lorikeet downloads the CJK packages and MeCab/UniDic dictionary (~526 MB) into `~/Library/Application Support/Lorikeet/cjk` in the background (keeping the installer slim and the signed `.app` untouched).
4. Once finished, the install button hides automatically and native Japanese & Mandarin speech is ready immediately.

Toggle **CJK text** (`Auto` / `Skip`) and **Han / Kanji** (`Japanese` / `Chinese`) right in **Settings… → General**.

*Developers running from source can also install into the project venv with `uv sync --extra cjk && uv run python -m unidic download`.*

## Features

### Menu Bar Icon & Settings
The menu bar shows the official monochrome **Lorikeet** template icon (automatically adapts to light/dark mode; dims with a slash when muted) and a live queue count badge.

Click it for:
- **Status** (`voice · speed · speaking/paused/auto-muted`).
- **Mute** (stops playback immediately and suppresses new speech).
- **Speak clipboard** & playback controls (**Pause / Resume**, **Skip queued**, **Stop speaking**).
- **Replay last** & **Recent replies** (last 10 spoken items).
- **Settings…** — tabbed native window with:
  - **General:** mode (`Summary only` / `Whole reply`), voice picker + preview, speed slider/presets (`0.25×`–`3×`), CJK options, interrupt-on-selection toggle, and **Launch at Login**.
  - **Hotkeys:** live shortcut recorder (`Esc` cancels, `⌫` clears) and **Reset to defaults**.
  - **Auto-mute:** **Screen lock** *(on by default)*, **Active microphone (calls)** *(opt-in)*, and **Focus / Do Not Disturb** *(opt-in)*. Runtime-only and never overwrites manual mute.
  - **Pronunciations:** manage custom word mappings, toggle built-in normalization rules, and live preview.
  - **Integrations:** API token copy/rotate, reveal Chrome extension folder, and install the Antigravity plugin.
- **Restart service** & **Quit Lorikeet**.

### Default Global Hotkeys
All enabled shortcuts use Carbon `RegisterEventHotKey` — **no Accessibility permissions required**:

| Action | Default Shortcut |
|---|---|
| Stop speaking | `⌃⌥S` (`ctrl+opt+s`) |
| Mute / Unmute | `⌃⌥M` (`ctrl+opt+m`) |
| Speak clipboard | `⌃⌥V` (`ctrl+opt+v`) |
| Speed up (`+0.25×`) | `⌃⌥=` (`ctrl+opt+=`) |
| Slow down (`-0.25×`) | `⌃⌥-` (`ctrl+opt+-`) |

*Note: **Speak selection** (`⌃⌥R` default) is enabled when running inside **`Lorikeet.app`**, where permission is scoped strictly to `Lorikeet.app` instead of a shared `python3.12` binary. Under the standalone `launchd` install, use **Speak clipboard** (`⌃⌥V`) or the **Speak with Lorikeet** Quick Action Service.*

### Per-Source Voices
Assign distinct voices by origin in `~/.lorikeet/settings.json` (resolution precedence: explicit `voice` arg → `voice_sources[source]` → default `voice`):

```bash
lorikeet settings_set '{"voice_sources":{"reply":"af_heart","clipboard":"bm_george","cli":"am_adam","extension":"bf_emma"}}'
```

Supported sources sent by built-in clients: `reply` (`speak_hook.py`), `selection` and `clipboard` (`menubar.py` / CLI), `cli` (`lorikeet say`), and `extension` (Chrome extension).

### Custom Pronunciation Dictionary
Create/edit `~/.lorikeet/pronunciations.yaml` (shared by `server.py`, `epub2audio.py`, and `pdf2audio.py`):

```bash
lorikeet pronounce edit
lorikeet pronounce disable kubectl
lorikeet pronounce enable kubectl
```

Supports plain whole-word entries (`nginx: engine x`) and toggleable built-in normalization rules (`roman_headings`, `references`, `version_numbers`, `units_and_ranges`, `commit_hashes`, and opt-in `citations`).

### `lorikeet` Command
```bash
lorikeet status | start | stop | restart | logs [n]
lorikeet mute | unmute
lorikeet skip | clear                  # skip = stop audio + clear queue; clear = drop backlog only
lorikeet pause | resume | toggle-pause
lorikeet history | replay [n]          # 1 = most recent item
lorikeet mode summary|full
lorikeet voice <name>                  # e.g. af_heart, am_adam, bf_emma
lorikeet speed <0.25-3.0>
lorikeet say "text" | say --clipboard | say --stdin
lorikeet token [--rotate]
lorikeet cjk auto|skip | cjk han ja|zh
lorikeet pronounce edit | enable <word> | disable <word>
```

Low-level access (any socket command, see [docs/DESIGN.md](docs/DESIGN.md)):
```bash
PYTHONPATH=~/.local/share/lorikeet ~/.local/share/lorikeet/.venv/bin/python -m lorikeet.controllers.lorikeet_client queue
PYTHONPATH=~/.local/share/lorikeet ~/.local/share/lorikeet/.venv/bin/python -m lorikeet.controllers.lorikeet_client settings_set '{"mode":"full"}'
PYTHONPATH=~/.local/share/lorikeet ~/.local/share/lorikeet/.venv/bin/python -m lorikeet.controllers.lorikeet_client auto_mute_set '{"reason":"screen_lock","active":false}'
```

### Turn It Off
- `lorikeet mute` (or `⌃⌥M`), or
- `lorikeet stop` (stops the service; all integrations stay silent), or
- Toggle the **Lorikeet** plugin in Antigravity's Customizations page if you only want to pause agent replies.

## Permissions & macOS System Settings

**Short answer:** Everything enabled by default in the `launchd` install runs with **no special macOS permissions** (no Accessibility, no Microphone recording, no Screen Recording, no Input Monitoring). When running **`Lorikeet.app`**, **Speak selection** is enabled and needs **Device Control and Data Access** (macOS 26 Tahoe) / **Accessibility** (older macOS) granted to `Lorikeet.app` only.

See [docs/PERMISSIONS_AND_SETTINGS.md](docs/PERMISSIONS_AND_SETTINGS.md) for the complete permission matrix, exact **System Settings** paths to check, and the step-by-step verification checklist.

## How It Works

```
Any app (hotkeys / Quick Action) ─┐
Chrome extension (127.0.0.1 HTTP) ┼─→ ~/.lorikeet/lorikeet.sock → queue → local TTS engine (Kokoro-82M) → afplay
Coding agents (e.g. Antigravity)  ┤
lorikeet CLI                      ┘
```

Details in [docs/DESIGN.md](docs/DESIGN.md). Requirements in [docs/PRD.md](docs/PRD.md). Roadmap in [roadmap/PRIORITY.md](roadmap/PRIORITY.md).

## Repository Layout

| Path | Purpose |
|---|---|
| `src/lorikeet/models/settings.py` | Service settings persistence (`settings.json`), voice catalog, speed clamping, and `resolve_voice()` |
| `src/lorikeet/models/prefs.py` | Menu-bar UI preferences persistence (`menubar.json`) |
| `src/lorikeet/models/text_processing.py` | Markdown cleaning, chunk splitting, `pick_text()`, and history previews |
| `src/lorikeet/models/pronunciations/` | Pronunciations subpackage: `loader.py` (YAML parsing, mtime cache, merge), `writer.py` (comment-preserving CRUD), and `rules/` (one file per built-in rule) |
| `src/lorikeet/views/settings_window.py` | Tabbed native AppKit Settings window (General, Hotkeys, Auto-mute, Pronunciations, Integrations) |
| `src/lorikeet/views/hotkey_recorder.py` | AppKit local key-monitor UI for live shortcut rebinding |
| `src/lorikeet/views/menu_icon.py` | Official Lorikeet monochrome menu bar template icon rendering |
| `src/lorikeet/assets/` | Bundled menu bar template PNG icons (`@1x` / `@2x`) |
| `src/lorikeet/controllers/server.py` | Service: TTS engine, FIFO queue, pause/resume, history/replay, per-source voices, runtime auto-mute, Unix-socket & loopback HTTP servers |
| `src/lorikeet/controllers/menubar.py` | Menu bar controller (`rumps` + badge, hotkeys, auto-mute watchers, Settings wiring) |
| `src/lorikeet/controllers/lorikeet_client.py` | Socket client shared by integrations, menu bar, and CLI |
| `src/lorikeet/controllers/speak_hook.py` | Antigravity `Stop` hook: skips muted/subagent/duplicate turns and sends the reply |
| `src/lorikeet/controllers/hotkeys.py` | Global macOS hotkey manager (Carbon `RegisterEventHotKey`) |
| `src/lorikeet/controllers/selection.py` | Clipboard reader & Accessibility-guarded selection capture |
| `src/lorikeet/controllers/context_mute.py` | Effective mute state + screen lock, CoreAudio mic, and Focus/DND watchers |
| `src/lorikeet/{server,menubar,speak_hook}.py` | Thin compatibility shims for launchd and hook entrypoints |
| `tools/audiobooks/epub2audio.py` | CLI tool to convert an EPUB into per-chapter MP3 audiobooks |
| `tools/audiobooks/pdf2audio.py` | CLI tool to convert a PDF into per-chapter MP3 audiobooks |
| `tools/audiobooks/companion_pdf.py` | Companion Visuals PDF generator (figures, graphs, and tables) |
| `tools/audiobooks/batch_convert.py` | Batch-convert a folder of EPUBs and PDFs to MP3 audiobooks |
| `deploy/homeserver_audiobook.sh` | Offload EPUB/PDF conversion to `homeserver` over SSH |
| `deploy/assets/` | Official `AppIcon.icns`, `AppIcon.png`, and menu bar template icons |
| `deploy/install.sh` | Installer / redeployer |
| `deploy/build_app.sh` | Relocatable `Lorikeet.app` / `.dmg` / Chrome extension zip builder |
| `deploy/lorikeet` | The `lorikeet` control command |
| `deploy/*.plist` | LaunchAgent definitions |
| `deploy/plugin/` | Antigravity plugin (manifest, hook config, rule) |
| `deploy/services/` | macOS Quick Action (`Speak with Lorikeet.workflow`) |
| `extension/` | Manifest V3 Chrome extension (popup, context menus, article extractor, icons) |
| `tests/` | `pytest` unit and mocked engine/socket integration test suite |
| `docs/` | PRD, design, permissions guide, packaging & extension plans |

## Files Outside This Repo (Created by the Installer)

| Path | What |
|---|---|
| `~/.local/share/lorikeet/` | Deployed runtime and venv |
| `~/.lorikeet/settings.json` | Voice, `voice_sources`, speed, mode, manual mute, CJK options |
| `~/.lorikeet/menubar.json` | Hotkey bindings, auto-mute toggles, selection interrupt preference |
| `~/.lorikeet/pronunciations.yaml` | Custom pronunciation dictionary (optional) |
| `~/.lorikeet/last_reply_hash` | Hash of last spoken reply (for deduplication) |
| `~/.lorikeet/lorikeet.sock` | Service socket (`0600`, exists while the service runs) |
| `~/.lorikeet/token` | Bearer token (`0600`) for the loopback HTTP listener / Chrome extension |
| `~/Library/LaunchAgents/com.user.lorikeet-{tts,menubar}.plist` | Login services |
| `~/Library/Logs/lorikeet.log`, `lorikeet-menubar.log` | Logs |
| `~/Library/Services/Speak with Lorikeet.workflow` | macOS Quick Action Service |
| `~/.gemini/config/plugins/lorikeet/` | Antigravity plugin |
| `~/.local/bin/lorikeet` | CLI symlink |

## EPUB to Audiobook CLI

Convert any `.epub` into per-chapter `.mp3` files (with ID3 title/album/artist/track tags and embedded cover art) using the local TTS model and `ffmpeg`:

```bash
# Inspect detected chapters and estimated duration
uv run tools/audiobooks/epub2audio.py book.epub --list-chapters

# Convert all chapters to MP3 (saves to <book>_audiobook/ next to the EPUB)
uv run tools/audiobooks/epub2audio.py book.epub

# Choose voice, speed, specific chapters, and output folder
uv run tools/audiobooks/epub2audio.py book.epub -v bm_george -s 1.1 -c 1-5 -o ./audiobook

# List available voices
uv run tools/audiobooks/epub2audio.py --list-voices
```

Existing chapter MP3s are skipped automatically so interrupted runs can resume; pass `--overwrite` to re-generate.

### Companion Visuals PDF (Technical Books)

Both `epub2audio.py` and `pdf2audio.py` automatically extract figures, graphs, and tables into `<Book Title> - Visuals.pdf` inside the output folder (grouped by chapter with numbered pages and PDF bookmarks) and speak references in the audio:

> *"Please see Figure 1 in the accompanying PDF, chapter 3, page 12."*

Pass `--no-companion-pdf` to disable this behavior.

## PDF to Audiobook CLI

Convert any text-based `.pdf` into per-chapter `.mp3` files (split by PDF bookmarks/TOC, or fixed page chunks when no TOC is present, with ID3 tags and page 1 embedded as cover art):

```bash
# Inspect detected chapters, page ranges, and estimated duration
uv run tools/audiobooks/pdf2audio.py book.pdf --list-chapters

# Convert all chapters to MP3 (saves to <book>_audiobook/ next to the PDF)
uv run tools/audiobooks/pdf2audio.py book.pdf

# Convert specific chapters or specific page ranges
uv run tools/audiobooks/pdf2audio.py book.pdf -v bm_george -s 1.1 -c 1-5 -o ./audiobook
uv run tools/audiobooks/pdf2audio.py book.pdf --pages 38-71

# Split into fixed page chunks or crop running headers/footers (in points)
uv run tools/audiobooks/pdf2audio.py book.pdf --pages-per-chapter 20 --margin-top 50 --margin-bottom 50
```

## Offload Conversions to Homeserver

Convert EPUBs and PDFs in the background on `homeserver` (`~/audiobook-converter/`) using `deploy/homeserver_audiobook.sh`:

```bash
# Upload ./to_convert/ to homeserver:~/audiobook-converter/inbox/
./deploy/homeserver_audiobook.sh push

# Start background batch conversion (accepts batch_convert.py flags like -v, -s, -w/--workers)
./deploy/homeserver_audiobook.sh start -v af_heart -s 1.0 -w 2

# Check status, tail logs, or stop
./deploy/homeserver_audiobook.sh status
./deploy/homeserver_audiobook.sh logs -f
./deploy/homeserver_audiobook.sh stop

# Pull completed audiobooks back to ./audiobooks/
./deploy/homeserver_audiobook.sh pull

# Re-sync scripts after local edits
./deploy/homeserver_audiobook.sh deploy
```

On the homeserver itself, `epub2audio`, `pdf2audio`, and `audiobook-batch` are also installed in `~/.local/bin/`.

## Testing & Verification

```bash
uv run pytest -v
```

See [docs/PERMISSIONS_AND_SETTINGS.md](docs/PERMISSIONS_AND_SETTINGS.md#3-how-to-verify-everything-is-working) for runtime verification checks and [epics/done/10-tests-and-hardening/CHECKLIST.md](epics/done/10-tests-and-hardening/CHECKLIST.md) for the reboot recovery and 24-hour soak test checklist.

## Uninstall

```bash
launchctl bootout gui/$(id -u)/com.user.lorikeet-tts
launchctl bootout gui/$(id -u)/com.user.lorikeet-menubar
rm ~/Library/LaunchAgents/com.user.lorikeet-{tts,menubar}.plist
rm -rf ~/.local/share/lorikeet ~/.lorikeet ~/.local/bin/lorikeet
rm -rf "$HOME/Library/Services/Speak with Lorikeet.workflow"
rm -rf ~/.gemini/config/plugins/lorikeet   # or uninstall from Customizations
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| Nothing is spoken | `lorikeet status`; check mute (icon shows a slash) or auto-mute status; `lorikeet logs`. |
| Service won't start | `lorikeet logs`; reinstall with `./deploy/install.sh`. |
| Icon missing | Hidden behind other icons or notch; `launchctl kickstart gui/$(id -u)/com.user.lorikeet-menubar`. |
| Hotkey won't register | Conflict with another app or macOS shortcut — rebind in **Settings → Hotkeys**. |
| Focus auto-mute doesn't trigger | Optional `Full Disk Access` may be needed for `~/Library/DoNotDisturb/DB/Assertions.json`. |
| Too much backlog | `lorikeet skip` (stop + clear) or `lorikeet clear` (drop queued only). |
| Odd pronunciation of rare words | Add an entry via `lorikeet pronounce edit`, or optional: `brew install espeak-ng`. |

## Security Note

- **Unix socket:** `~/.lorikeet/lorikeet.sock` uses `0600` permissions so only your local user account can connect.
- **Loopback HTTP API:** binds exclusively to `127.0.0.1` (default port `18765`, never exposed to the LAN), requires a `0600` Bearer token (`~/.lorikeet/token`), and sends no permissive CORS headers.
