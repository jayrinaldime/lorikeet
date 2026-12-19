# Kokoro Voice for Antigravity

Listen to your AI agent instead of reading it. After every agent turn, a local text-to-speech model ([Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M)) reads the reply aloud. Everything runs on your Mac: no cloud, no API key, no cost.

- Works in **every workspace** through an Antigravity plugin (`kokoro-voice`).
- Speaks a **short summary** or the **whole reply**, your choice.
- **Menu bar icon** to mute, change voice, speed, mode and the icon itself.
- Replies are **queued** and never cut each other off; audio is generated just-in-time (max 5 files buffered).
- Runs as a **background service** that starts at login.

macOS only (uses `afplay`, launchd and the menu bar).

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
5. Put the `kokoro` command at `~/.local/bin/kokoro`.

Re-run `./deploy/install.sh` after editing any file in this repo to redeploy. The model takes ~10 s to load after (re)start.

## Use

Just talk to the agent: the final reply of each turn is spoken. The agent is asked (by the plugin's rule) to end replies with a spoken summary:

```
<speak>One to three plain sentences ...</speak>
```

| Mode | What is spoken |
|---|---|
| **Summary only** (default) | The `<speak>` block; if missing, the opening ~300 characters of the reply. |
| **Whole reply** | The entire reply (up to 6,000 characters), markdown cleaned up, followed by the `<speak>` summary. |

### Menu bar icon
Click it for: status, Mute, What to speak, Speed (1×–2×), Voice (28), Menu bar icon (10 choices), Stop speaking, Restart service.

### `kokoro` command
```
kokoro status | start | stop | restart | logs [n]
kokoro mute | unmute | skip          # skip = stop audio and clear the queue
kokoro mode summary|full
kokoro voice <name>                  # e.g. af_heart, am_adam, bf_emma
kokoro speed <0.5-2.5>
kokoro say "text"
```

Settings are saved in `~/.kokoro-tts/settings.json` and shared by the menu bar icon and the CLI.

Low-level access (any socket command, see [docs/DESIGN.md](docs/DESIGN.md)):
```
~/.local/share/kokoro-tts/.venv/bin/python ~/.local/share/kokoro-tts/kokoro_client.py queue
~/.local/share/kokoro-tts/.venv/bin/python ~/.local/share/kokoro-tts/kokoro_client.py settings_set '{"mode":"full"}'
```

### Turn it off
- Toggle the **Kokoro Voice** plugin in Antigravity's Customizations page, or
- `kokoro mute`, or
- `kokoro stop` (stops the service; the hook then stays silent).

## How it works (short)

```
Antigravity Stop hook → speak_hook.py → reply over ~/.kokoro-tts/kokoro.sock → queue → Kokoro → afplay
                                            ↑
                     menu bar app / kokoro CLI (same socket commands)
```

Details in [docs/DESIGN.md](docs/DESIGN.md). Requirements in [docs/PRD.md](docs/PRD.md). Roadmap in [docs/PLAN.md](docs/PLAN.md).

## Repository layout

| Path | Purpose |
|---|---|
| `server.py` | Service: model, queue engine, Unix-socket server |
| `kokoro_client.py` | Socket client shared by hook, menu bar and CLI |
| `speak_hook.py` | Antigravity `Stop` hook: sends the reply to the service |
| `menubar.py` | Menu bar app (rumps + SF Symbols) |
| `epub2audio.py` | CLI tool to convert an EPUB into per-chapter MP3 audiobooks |
| `pdf2audio.py` | CLI tool to convert a PDF into per-chapter MP3 audiobooks |
| `companion_pdf.py` | Companion Visuals PDF generator (figures, graphs, and tables) |
| `batch_convert.py` | Batch-convert a folder of EPUBs and PDFs to MP3 audiobooks |
| `deploy/homeserver_audiobook.sh` | Offload EPUB/PDF conversion to `homeserver` over SSH |
| `deploy/install.sh` | Installer / redeployer |
| `deploy/kokoro` | The `kokoro` control command |
| `deploy/*.plist` | LaunchAgent definitions |
| `deploy/plugin/` | Antigravity plugin (manifest, hook config, rule) |
| `docs/` | PRD, design, plan |

## Files outside this repo (created by the installer)

| Path | What |
|---|---|
| `~/.local/share/kokoro-tts/` | Deployed runtime and venv |
| `~/.kokoro-tts/settings.json` | Voice, speed, mode, mute |
| `~/.kokoro-tts/kokoro.sock` | Service socket (exists while the service runs) |
| `~/.kokoro-tts/menubar.json` | Chosen menu bar icon |
| `~/Library/LaunchAgents/com.user.kokoro-{tts,menubar}.plist` | Login services |
| `~/Library/Logs/kokoro-tts.log`, `kokoro-menubar.log` | Logs |
| `~/.gemini/config/plugins/kokoro-voice/` | Plugin |
| `~/.local/bin/kokoro` | CLI symlink |

## EPUB to Audiobook CLI

Convert any `.epub` into per-chapter `.mp3` files (with ID3 title/album/artist/track tags and embedded cover art) using local Kokoro-82M and `ffmpeg`:

```bash
# Inspect detected chapters and estimated duration
uv run epub2audio.py book.epub --list-chapters

# Convert all chapters to MP3 (saves to <book>_audiobook/ next to the EPUB)
uv run epub2audio.py book.epub

# Choose voice, speed, specific chapters, and output folder
uv run epub2audio.py book.epub -v bm_george -s 1.1 -c 1-5 -o ./audiobook

# List available voices
uv run epub2audio.py --list-voices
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
uv run pdf2audio.py book.pdf --list-chapters

# Convert all chapters to MP3 (saves to <book>_audiobook/ next to the PDF)
uv run pdf2audio.py book.pdf

# Convert specific chapters or specific page ranges
uv run pdf2audio.py book.pdf -v bm_george -s 1.1 -c 1-5 -o ./audiobook
uv run pdf2audio.py book.pdf --pages 38-71

# Split into fixed page chunks or crop running headers/footers (in points)
uv run pdf2audio.py book.pdf --pages-per-chapter 20 --margin-top 50 --margin-bottom 50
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

## Uninstall

```bash
launchctl bootout gui/$(id -u)/com.user.kokoro-tts
launchctl bootout gui/$(id -u)/com.user.kokoro-menubar
rm ~/Library/LaunchAgents/com.user.kokoro-{tts,menubar}.plist
rm -rf ~/.local/share/kokoro-tts ~/.kokoro-tts ~/.local/bin/kokoro
rm -rf ~/.gemini/config/plugins/kokoro-voice   # or uninstall from Customizations
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| Nothing is spoken | `kokoro status`; check mute (icon shows a slash); `kokoro logs`. |
| Service won't start | `kokoro logs`; reinstall with `./deploy/install.sh`. |
| Icon missing | Hidden behind other icons or notch; `launchctl kickstart gui/$(id -u)/com.user.kokoro-menubar`. |
| Too much backlog | `kokoro skip` or "Stop speaking" in the menu. |
| Odd pronunciation of rare words | Optional: `brew install espeak-ng`. |

## Security note

The service listens only on a Unix socket (`~/.kokoro-tts/kokoro.sock`, permissions `0600`). Only your user account can talk to it; there is no network port, so web pages and other users cannot reach it.
