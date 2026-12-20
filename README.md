# Kokoro Voice for Antigravity

Listen to your AI agent instead of reading it. After every agent turn, a local text-to-speech model ([Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M)) reads the reply aloud. Everything runs on your Mac: no cloud, no API key, no cost.

- Works in **every workspace** through an Antigravity plugin (`kokoro-voice`).
- Speaks a **short summary** or the **whole reply**, your choice.
- **Menu bar icon** with live queue badge to mute, pause/resume, rewind/replay, change voice, speed, mode, auto-mute, hotkeys, and the icon itself.
- **Global macOS hotkeys** (zero Accessibility permissions needed) + live **Hotkey Recorder UI**.
- **Per-source voices** (`reply`, `selection`, `clipboard`, `cli`, `extension`) and a shared **custom pronunciation dictionary**.
- **Context auto-mute** for screen lock, active microphone (calls), and Focus / Do Not Disturb without overwriting manual mute.
- Replies are **queued** FIFO and never cut each other off; audio is generated just-in-time (max 5 files buffered).
- Runs as a **background service** that starts at login.

macOS only (uses `afplay`, `launchd`, Carbon hotkeys, CoreAudio, and the menu bar).

## Install

Requirements: macOS, [uv](https://docs.astral.sh/uv/), internet for the first run (model and voices, ~400 MB).

```bash
./deploy/install.sh
```

This will:
1. Copy the runtime to `~/.local/share/kokoro-tts/` (own Python 3.12 venv, off any external drive).
2. Download the model and all voices once.
3. Install and start two LaunchAgents: `com.user.kokoro-tts` (the service) and `com.user.kokoro-menubar` (the icon).
4. Install the Antigravity plugin at `~/.gemini/config/plugins/kokoro-voice/`.
5. Install the **Speak with Kokoro** Quick Action Service at `~/Library/Services/Speak with Kokoro.workflow`.
6. Put the `kokoro` command at `~/.local/bin/kokoro`.

Re-run `./deploy/install.sh` after editing any file in this repo to redeploy. The model takes ~10 s to load after (re)start.

### Optional: Japanese & Mandarin Chinese (CJK)

Install the optional `cjk` extras to enable native Japanese (`j`) and Mandarin Chinese (`z`) playback (otherwise Kokoro falls back to speaking `"Japanese text"` / `"Chinese text"` once per span, or skips them in `skip` mode).

> **Japanese requires an extra dictionary download (~526 MB):** installing `misaki[ja]` does **not** bundle the MeCab/UniDic dictionary (`unidic/dicdir/mecabrc`). Run `python -m unidic download` once per environment after installing the extra.

```bash
# Project venv:
uv sync --extra cjk
uv run python -m unidic download

# Packaged KokoroVoice.app:
PYTHONHOME="/Applications/KokoroVoice.app/Contents/Resources/python" \
PYTHONPATH="/Applications/KokoroVoice.app/Contents/Resources/venv/lib/python3.12/site-packages" \
  "/Applications/KokoroVoice.app/Contents/Resources/venv/bin/python3" -m unidic download
```

Then restart the service / `KokoroVoice.app`. Toggle **CJK text** (`Auto` / `Skip`) and **Han / Kanji** (`Japanese` / `Chinese`) in **Settings → General**, or via:

```bash
kokoro cjk auto        # or: kokoro cjk skip
kokoro cjk han ja      # or: kokoro cjk han zh
```

## Features

### Speaking Modes
The agent is asked (by the plugin's rule) to end replies with a spoken summary:

```
<speak>One to three plain sentences ...</speak>
```

| Mode | What is spoken |
|---|---|
| **Summary only** (default) | The `<speak>` block; if missing, the opening ~300 characters of the reply. |
| **Whole reply** | The entire reply (up to 6,000 characters), markdown cleaned up, followed by the `<speak>` summary. |

The Antigravity hook automatically **skips subagent turns**, **deduplicates consecutive identical replies**, and **exits early when muted**.

### Menu Bar Icon
Click it for:
- **Status** (`voice · speed · speaking/paused/auto-muted`) + live queue count badge next to the icon.
- **Mute** (stops playback immediately and suppresses new replies).
- **Auto-mute** submenu: **Screen lock** *(on by default)*, **Active microphone (calls)** *(opt-in)*, **Focus / Do Not Disturb** *(opt-in)*. Auto-mute reasons are runtime-only and never overwrite your saved manual mute preference.
- **What to speak** (`Summary only` / `Whole reply`).
- **Speed** (`1×`–`2×`, plus **Speed up** / **Slow down** by `±0.25×`, clamped `0.5–2.5×`).
- **Voice** (28 American & British English voices).
- **Menu bar icon** (10 SF Symbol choices).
- **Hotkeys** submenu: click any action to rebind its shortcut live (`Esc` cancels, `⌫` clears), or **Reset to defaults**.
- **Speak clipboard** & **Interrupt playback for selection** toggle.
- **Pause / Resume**, **Skip queued** (drops backlog, keeps current sentence playing), **Stop speaking** (stops + clears queue).
- **Replay last** & **Recent replies** (last 10 spoken replies).
- **Restart service** & **Quit menu icon**.

### Default Global Hotkeys
All enabled shortcuts use Carbon `RegisterEventHotKey` — **no Accessibility permissions required**:

| Action | Default Shortcut |
|---|---|
| Stop speaking | `⌃⌥S` (`ctrl+opt+s`) |
| Mute / Unmute | `⌃⌥M` (`ctrl+opt+m`) |
| Speak clipboard | `⌃⌥V` (`ctrl+opt+v`) |
| Speed up (`+0.25×`) | `⌃⌥=` (`ctrl+opt+=`) |
| Slow down (`-0.25×`) | `⌃⌥-` (`ctrl+opt+-`) |

*Note: **Speak selection** (`⌃⌥R` default) is automatically enabled when running inside the packaged **`KokoroVoice.app`** bundle (Epic 16), where permission is scoped strictly to `KokoroVoice.app` instead of a shared `python3.12` binary. Grant permission in **System Settings → Privacy & Security → Device Control and Data Access** (or **Accessibility** on older macOS). Under the standalone `launchd` install, use **Speak clipboard** (`⌃⌥V`) or the **Speak with Kokoro** Quick Action Service instead.*

### Per-Source Voices
Assign distinct voices by origin in `~/.kokoro-tts/settings.json` (resolution precedence: explicit `voice` arg → `voice_sources[source]` → default `voice`):

```bash
kokoro settings_set '{"voice_sources":{"reply":"af_heart","clipboard":"bm_george","cli":"am_adam"}}'
```

Supported sources sent by built-in clients: `reply` (`speak_hook.py`), `selection` and `clipboard` (`menubar.py` / CLI), `cli` (`kokoro say`), and `extension` (Chrome extension).

### Chrome Extension (Read Web Pages Aloud)
The service also runs a loopback-only HTTP listener on `127.0.0.1:18765` (configurable via `KOKORO_HTTP_PORT`) secured with a Bearer token stored in `~/.kokoro-tts/token` (`0600`) and no permissive CORS headers.

1. Open `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, and select the `extension/` folder.
2. Print your API token:
   ```bash
   kokoro token
   ```
3. Click the **Kokoro Voice** extension icon, paste the token, and click **Save & check** (status turns **Connected**).
4. Right-click any page or selection and choose **Read selection with Kokoro** or **Read page with Kokoro**, or use the toolbar popup. Chrome respects the global mute switch.

Rotate the token at any time (invalidating the old one after restart):
```bash
kokoro token --rotate
```

See [docs/CHROME_EXTENSION_INSTALL.md](docs/CHROME_EXTENSION_INSTALL.md) for the full Chrome setup and troubleshooting guide.

### Custom Pronunciation Dictionary
Create/edit `~/.kokoro-tts/pronunciations.yaml` (shared by `server.py`, `epub2audio.py`, and `pdf2audio.py`):

```bash
kokoro pronounce edit
kokoro pronounce disable kubectl
kokoro pronounce enable kubectl
```

Supports plain whole-word entries (`nginx: engine x`) and toggleable built-in normalization rules (`roman_headings`, `references`, `version_numbers`, `units_and_ranges`, `commit_hashes`, and opt-in `citations`).

### `kokoro` Command
```bash
kokoro status | start | stop | restart | logs [n]
kokoro mute | unmute
kokoro skip | clear                  # skip = stop audio + clear queue; clear = drop backlog only
kokoro pause | resume | toggle-pause
kokoro history | replay [n]          # 1 = most recent reply
kokoro mode summary|full
kokoro voice <name>                  # e.g. af_heart, am_adam, bf_emma
kokoro speed <0.5-2.5>
kokoro say "text" | say --clipboard | say --stdin
kokoro token [--rotate]
kokoro pronounce edit | enable <word> | disable <word>
```

Low-level access (any socket command, see [docs/DESIGN.md](docs/DESIGN.md)):
```bash
PYTHONPATH=~/.local/share/kokoro-tts ~/.local/share/kokoro-tts/.venv/bin/python -m kokoro_voice.kokoro_client queue
PYTHONPATH=~/.local/share/kokoro-tts ~/.local/share/kokoro-tts/.venv/bin/python -m kokoro_voice.kokoro_client settings_set '{"mode":"full"}'
PYTHONPATH=~/.local/share/kokoro-tts ~/.local/share/kokoro-tts/.venv/bin/python -m kokoro_voice.kokoro_client auto_mute_set '{"reason":"screen_lock","active":false}'
```

### Turn It Off
- Toggle the **Kokoro Voice** plugin in Antigravity's Customizations page, or
- `kokoro mute` (or `⌃⌥M`), or
- `kokoro stop` (stops the service; the hook then stays silent).

## Packaged macOS App (`KokoroVoice.app` / `.dmg`)

Build a self-contained drag-and-drop bundle (includes `src/kokoro_voice/`, `deploy/plugin/`, `extension/`, `AppIcon.icns`, and a relocatable embedded Python; downloads `Kokoro-82M` weights on first launch into `~/Library/Application Support/KokoroVoice/hf_cache`):

```bash
deploy/build_app.sh
```

This outputs `dist/KokoroVoice.app` and `dist/KokoroVoice.dmg`. Drag `KokoroVoice.app` into `/Applications`. Inside **Settings… → Integrations**, you can copy/rotate the API token, reveal the bundled Chrome `extension/` folder, and install the Antigravity plugin. See [docs/MACOS_PACKAGING.md](docs/MACOS_PACKAGING.md) for architecture details.

## Permissions & macOS System Settings

**Short answer:** Everything enabled by default in the `launchd` install runs with **no special macOS permissions** (no Accessibility, no Microphone recording, no Screen Recording, no Input Monitoring). When running **`KokoroVoice.app`**, **Speak selection** is enabled and needs **Device Control and Data Access** (macOS 26 Tahoe) / **Accessibility** (older macOS) granted to `KokoroVoice.app` only.

See [docs/PERMISSIONS_AND_SETTINGS.md](docs/PERMISSIONS_AND_SETTINGS.md) for the complete permission matrix, exact **System Settings** paths to check (Login Items, Sound, Keyboard Services, Notifications, optional Full Disk Access for Focus/DND auto-mute), and the step-by-step verification checklist.

## How It Works

```
Antigravity Stop hook → speak_hook.py → reply over ~/.kokoro-tts/kokoro.sock → queue → Kokoro → afplay
                                            ↑
                     menu bar app / global hotkeys / kokoro CLI (same socket commands)
```

Details in [docs/DESIGN.md](docs/DESIGN.md). Requirements in [docs/PRD.md](docs/PRD.md). Roadmap in [roadmap/PRIORITY.md](roadmap/PRIORITY.md).

## Repository Layout

| Path | Purpose |
|---|---|
| `src/kokoro_voice/models/settings.py` | Service settings persistence (`settings.json`), voice catalog, speed clamping, and `resolve_voice()` |
| `src/kokoro_voice/models/prefs.py` | Menu-bar UI preferences persistence (`menubar.json`) |
| `src/kokoro_voice/models/text_processing.py` | Markdown cleaning, chunk splitting, `pick_text()`, and history previews |
| `src/kokoro_voice/models/pronunciations/` | Pronunciations subpackage: `loader.py` (YAML parsing, mtime cache, merge), `writer.py` (comment-preserving CRUD), and `rules/` (one file per built-in rule: `roman_headings`, `references`, `version_numbers`, `units_and_ranges`, `commit_hashes`, `citations`) |
| `src/kokoro_voice/views/settings_window.py` | Tabbed native AppKit Settings window (General, Hotkeys, Auto-mute, Pronunciations with live preview & Edit menu) |
| `src/kokoro_voice/views/hotkey_recorder.py` | AppKit local key-monitor UI for live shortcut rebinding |
| `src/kokoro_voice/views/menu_icon.py` | SF Symbol status-item icon rendering |
| `src/kokoro_voice/controllers/server.py` | Service: model, FIFO queue engine, pause/resume, history/replay, per-source voices, runtime auto-mute, Unix-socket & loopback HTTP servers |
| `src/kokoro_voice/controllers/menubar.py` | Menu bar controller (`rumps` + badge, hotkeys, auto-mute watchers, Settings wiring) |
| `src/kokoro_voice/controllers/kokoro_client.py` | Socket client shared by hook, menu bar, and CLI |
| `src/kokoro_voice/controllers/speak_hook.py` | Antigravity `Stop` hook: skips muted/subagent/duplicate turns and sends the reply |
| `src/kokoro_voice/controllers/hotkeys.py` | Global macOS hotkey manager (Carbon `RegisterEventHotKey`) |
| `src/kokoro_voice/controllers/selection.py` | Clipboard reader & Accessibility-guarded selection capture |
| `src/kokoro_voice/controllers/context_mute.py` | Effective mute state + screen lock, CoreAudio mic, and Focus/DND watchers |
| `src/kokoro_voice/{server,menubar,speak_hook}.py` | Thin compatibility shims for launchd and Antigravity hook entrypoints |
| `tools/audiobooks/epub2audio.py` | CLI tool to convert an EPUB into per-chapter MP3 audiobooks |
| `tools/audiobooks/pdf2audio.py` | CLI tool to convert a PDF into per-chapter MP3 audiobooks |
| `tools/audiobooks/companion_pdf.py` | Companion Visuals PDF generator (figures, graphs, and tables) |
| `tools/audiobooks/batch_convert.py` | Batch-convert a folder of EPUBs and PDFs to MP3 audiobooks |
| `deploy/homeserver_audiobook.sh` | Offload EPUB/PDF conversion to `homeserver` over SSH |
| `deploy/install.sh` | Installer / redeployer |
| `deploy/kokoro` | The `kokoro` control command |
| `deploy/*.plist` | LaunchAgent definitions |
| `deploy/plugin/` | Antigravity plugin (manifest, hook config, rule) |
| `deploy/services/` | macOS Quick Action (`Speak with Kokoro.workflow`) |
| `extension/` | Manifest V3 Chrome extension (popup, context menus, article extractor) |
| `tests/` | `pytest` unit and mocked engine/socket integration test suite |
| `docs/` | PRD, design, permissions guide, packaging & extension plans |

## Files Outside This Repo (Created by the Installer)

| Path | What |
|---|---|
| `~/.local/share/kokoro-tts/` | Deployed runtime and venv |
| `~/.kokoro-tts/settings.json` | Voice, `voice_sources`, speed, mode, manual mute |
| `~/.kokoro-tts/menubar.json` | Menu bar icon, hotkey bindings, auto-mute toggles, selection interrupt preference |
| `~/.kokoro-tts/pronunciations.yaml` | Custom pronunciation dictionary (optional) |
| `~/.kokoro-tts/last_reply_hash` | Hash of last spoken reply (for deduplication) |
| `~/.kokoro-tts/kokoro.sock` | Service socket (`0600`, exists while the service runs) |
| `~/.kokoro-tts/token` | Bearer token (`0600`) for the loopback HTTP listener / Chrome extension |
| `~/Library/LaunchAgents/com.user.kokoro-{tts,menubar}.plist` | Login services |
| `~/Library/Logs/kokoro-tts.log`, `kokoro-menubar.log` | Logs |
| `~/Library/Services/Speak with Kokoro.workflow` | macOS Quick Action Service |
| `~/.gemini/config/plugins/kokoro-voice/` | Antigravity plugin |
| `~/.local/bin/kokoro` | CLI symlink |

## EPUB to Audiobook CLI

Convert any `.epub` into per-chapter `.mp3` files (with ID3 title/album/artist/track tags and embedded cover art) using local Kokoro-82M and `ffmpeg`:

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
launchctl bootout gui/$(id -u)/com.user.kokoro-tts
launchctl bootout gui/$(id -u)/com.user.kokoro-menubar
rm ~/Library/LaunchAgents/com.user.kokoro-{tts,menubar}.plist
rm -rf ~/.local/share/kokoro-tts ~/.kokoro-tts ~/.local/bin/kokoro
rm -rf "$HOME/Library/Services/Speak with Kokoro.workflow"
rm -rf ~/.gemini/config/plugins/kokoro-voice   # or uninstall from Customizations
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| Nothing is spoken | `kokoro status`; check mute (icon shows a slash) or auto-mute status; `kokoro logs`. |
| Service won't start | `kokoro logs`; reinstall with `./deploy/install.sh`. |
| Icon missing | Hidden behind other icons or notch; `launchctl kickstart gui/$(id -u)/com.user.kokoro-menubar`. |
| Hotkey won't register | Conflict with another app or macOS shortcut — rebind in menu bar **Hotkeys**. |
| Focus auto-mute doesn't trigger | Optional `Full Disk Access` may be needed for `~/Library/DoNotDisturb/DB/Assertions.json`. |
| Too much backlog | `kokoro skip` (stop + clear) or `kokoro clear` (drop queued only). |
| Odd pronunciation of rare words | Add an entry via `kokoro pronounce edit`, or optional: `brew install espeak-ng`. |

## Security Note

The service listens only on a Unix socket (`~/.kokoro-tts/kokoro.sock`, permissions `0600`). Only your user account can talk to it; there is no network port, so web pages and other users cannot reach it.
