# Design: Kokoro Voice for Antigravity

Companion to [PRD.md](PRD.md). Describes the system as built. Updated 2026-12-20 (Epics 01–08, 10–13, 17).

## 1. Architecture

```mermaid
flowchart LR
    IDE["Antigravity agent"] -- "Stop hook (JSON on stdin)" --> Hook["speak_hook.py"]
    Hook -- "read last reply" --> TR[("transcript.jsonl")]
    Hook -- "reply (source='reply')" --> API
    subgraph Svc["kokoro-tts service (launchd, ~/.kokoro-tts/kokoro.sock)"]
      API["socket server (JSON lines)"] --> Pick["pick_text(mode)"]
      Pick --> Pron["apply_pronunciations()"]
      Pron --> Pending[["pending text chunks"]]
      Pending --> Prod["producer thread (Kokoro)"]
      Prod -- "needs a free slot (max 5)" --> Ready[["ready audio files"]]
      Ready --> Player["player thread (afplay, SIGSTOP/SIGCONT)"]
      API --- Cfg[("~/.kokoro-tts/settings.json")]
      API --- Hist[("in-memory history (maxlen 10)")]
      API --- Auto["auto_muted_reasons (runtime set)"]
    end
    Bar["menubar.py (launchd)\n+ hotkeys + recorder + context_mute"] -- "socket" --> API
    CLI["kokoro command"] -- "socket / launchctl" --> API
    User["User"] --> Bar
    User --> CLI
```

## 2. Components

| Component | File | Role |
|---|---|---|
| Service controller | `controllers/server.py` | Model, FIFO queue engine, pause/resume (`SIGSTOP`/`SIGCONT`), bounded history/replay, per-source voice resolution, runtime auto-mute, Unix-socket & HTTP servers. |
| Client | `controllers/kokoro_client.py` | Standard-library client shared by hook, menu bar, and CLI; also a small command-line tool. |
| Hook | `controllers/speak_hook.py` | On `Stop`: exits early if muted/subagent/duplicate, reads final reply (falling back to `transcript_full.jsonl` when truncated), sends it with `source="reply"`. |
| Menu bar controller | `controllers/menubar.py` | `rumps` app; status + queue depth badge, mute, pause/resume, skip queued, stop, replay/recent replies, clipboard, Settings window wiring, restart. Polls every 3 s. |
| Global hotkeys | `controllers/hotkeys.py` | Carbon `RegisterEventHotKey` manager (no Accessibility needed). Persists bindings in `~/.kokoro-tts/menubar.json`. |
| Selection / clipboard | `controllers/selection.py` | `NSPasteboard` clipboard reader and Accessibility-guarded selection capture (hotkey disabled in menu bar until `KokoroVoice.app` packaging in Epic 16). |
| Context auto-mute | `controllers/context_mute.py` | `EffectiveMuteState`, `ScreenLockWatcher` (`NSDistributedNotificationCenter`), CoreAudio `is_mic_active()`, best-effort `is_focus_active()` (Focus/DND), `PollingWatcher`, and pref helpers. |
| Settings view | `views/settings_window.py` | Tabbed AppKit Settings window (General, Hotkeys, Auto-mute, Pronunciations with live preview box, Play button, and Edit menu for ⌘C/⌘V/⌘X/⌘A/⌘Z). |
| Hotkey recorder view | `views/hotkey_recorder.py` | AppKit local key-monitor UI for live shortcut rebinding (no typing, no restart). |
| Menu icon view | `views/menu_icon.py` | SF Symbol status-item icon rendering (`symbol`, `render`, `ICON_CHOICES`). |
| Settings model | `models/settings.py` | `settings.json` persistence, voice catalog, speed clamping, and `resolve_voice()`. |
| Prefs model | `models/prefs.py` | `menubar.json` persistence for icon and `selection_interrupt`. |
| Text processing model | `models/text_processing.py` | `clean_text()`, `split_chunks()`, `pick_text()`, and `format_preview()`. |
| Pronunciations model | `models/pronunciations/` | `loader.py` (YAML parsing, mtime cache, merge), `writer.py` (comment-preserving CRUD), and `rules/` (`roman_headings`, `references`, `version_numbers`, `units_and_ranges`, `commit_hashes`, `citations`; `references` runs before `roman_headings`, dictionary matching is case-insensitive). |
| Top-level shims | `server.py`, `menubar.py`, `speak_hook.py` | Thin `sys.modules` / `__main__` shims keeping launchd plist and Antigravity hook entrypoints compatible. |
| CLI | `deploy/kokoro` | Wraps `launchctl`, `kokoro_client.py`, clipboard/stdin speaking, history/replay, and pronunciation editing. |
| Quick Action | `deploy/services/Speak with Kokoro.workflow` | Zero-permission macOS Services menu item for selected text. |
| Plugin | `deploy/plugin/` | `plugin.json`, `hooks.json` (Stop hook), `rules/AGENTS.md` (asks the agent for a `<speak>` summary). |
| LaunchAgents | `deploy/*.plist` | `com.user.kokoro-tts`, `com.user.kokoro-menubar` (`RunAtLoad`, `KeepAlive`). |
| Installer | `deploy/install.sh` | Deploys runtime, voices, LaunchAgents, plugin, Quick Action Service, and CLI. Idempotent. |

## 3. Deployment Layout

Repo (source) → `install.sh` → `~/.local/share/kokoro-tts/` (copies the entire `src/kokoro_voice/` package including `models/`, `views/`, `controllers/`, and top-level shims, plus `pyproject.toml`, `uv.lock`, `kokoro`, and a `uv`-managed Python 3.12 venv). The plugin's `hooks.json` is generated with absolute paths into this runtime. Per-user LaunchAgents run in the GUI session so `afplay`, Carbon hotkeys, and the menu bar work properly.

Dependencies: `kokoro`, `soundfile`, `numpy`, `rumps`, `pyyaml`, and the spaCy model `en-core-web-sm` as a direct wheel. All voices are pre-downloaded at install time.

## 4. Choosing What to Speak & Cleaning

The `reply` command (`{"cmd":"reply","text":...,"source":"reply"}`) receives the full reply. The saved `mode` decides:

| Mode | Text |
|---|---|
| `summary` | Content of the first `<speak>…</speak>`; if absent, the first ~300 characters of the cleaned reply, cut at a sentence end when possible. |
| `full` | The reply minus the `<speak>` block (capped at 6,000 characters), followed by the `<speak>` summary. |

If manually muted or any runtime auto-mute reason is active (`is_effectively_muted(s)`), nothing is queued. Text is cleaned (`clean_text`): fenced code → `"code block omitted."`, inline code/links/emphasis/tables stripped, URLs → `"link"`, followed by `apply_pronunciations()`.

## 5. Voice Resolution (Per-Source)

`resolve_voice(args, settings, source)` resolves voices in order:
1. Explicit valid `args["voice"]` (in `ALL_VOICES`).
2. Valid `settings["voice_sources"][source]`.
3. Valid `settings["voice"]` (else default `af_heart`).

Clients pass `source`: `reply` (`speak_hook.py`), `selection` / `clipboard` (`menubar.py` and CLI), `cli` (`kokoro say`), and `extension` (reserved for Epic 15).

## 6. Queue Engine, Pause & History

State: `pending` (deque of `(epoch, text chunk, voice, speed)`), `audio_q` (finished WAV paths), `slots = Semaphore(5)`, `epoch` counter, `paused` flag + `pause_event`, and `history` (`deque(maxlen=10)`).

```mermaid
sequenceDiagram
    participant H as Hook / Client
    participant A as Service
    participant P as Producer
    participant Q as audio_q
    participant L as Player
    H->>A: reply / speak(text, source)
    A->>A: pick_text, clean, pronounce, split_chunks, record history, append to pending
    loop while pending is not empty
      P->>P: slots.acquire() (blocks while 5 are ready)
      P->>P: Kokoro generates one chunk
      P->>Q: put(wav)
    end
    L->>Q: get()
    L->>P: slots.release() (buffer 5->4, producer resumes)
    L->>L: wait if paused, otherwise afplay wav and delete it
```

- **No interruption**: requests append FIFO across all sources (selection/clipboard optionally sends `stop` first when `selection_interrupt` is enabled).
- **Lazy**: text stays text until a slot is free; at most 5 WAV files on disk.
- **Chunking** (`split_chunks`): split at sentence ends, merge pieces < 50 chars, break pieces > 250 chars at commas.
- **Clear queue (skip backlog)**: `epoch += 1`, clear `pending`, drain `audio_q` and delete queued WAVs; currently playing sentence finishes.
- **Stop**: `clear_queue()` plus sends `SIGCONT` (if paused) and terminates `afplay`.
- **Pause / Resume**: sends `SIGSTOP` / `SIGCONT` to `afplay` and clears/sets `pause_event`.
- **History / Replay**: bounded 10-entry ring buffer survives `stop`/`clear_all`. `replay` re-enqueues chunks without duplicating history entries.
- **Mute**: setting `muted=true` persists to `settings.json` and calls `clear_all()`. Runtime `auto_mute_set` updates `auto_muted_reasons` and calls `clear_all()` when activating, without ever touching `settings.json`.

## 7. Protocol (Unix Socket, Newline-Delimited JSON)

Socket: `~/.kokoro-tts/kokoro.sock` (override with `KOKORO_SOCK`), mode `0600`, directory `0700`. One JSON object per line in each direction. Requests over 1 MB are rejected; idle connections close after 10 s.

| Command | Args | Purpose |
|---|---|---|
| `reply` | `text`, optional `source` | Hook entry: full reply, `mode` decides what is spoken. |
| `speak` | `text`, optional `voice`, `speed`, `source`, `force` | Speak given text (queued). |
| `stop` | | Stop audio and clear everything. |
| `clear_queue` | | Drop queued backlog; keep current sentence playing. |
| `pause` / `resume` / `toggle_pause` | | Freeze/resume playback via `SIGSTOP`/`SIGCONT`. |
| `history` | | List recent spoken replies (newest first, up to 10). |
| `replay` | optional `index`, `chunk_offset`, `interrupt`, `force`, `voice`, `speed`, `source` | Replay a history entry. |
| `queue` | | `pending_chunks`, `ready_audio`, `max_ready`, `paused`. |
| `settings_get` | | Settings + `auto_muted_reasons`, `effective_muted`, `voices`. |
| `settings_set` | any of `voice`, `voice_sources`, `speed` (0.5–2.5), `muted`, `mode` | Persisted; `muted=true` calls `clear_all()`. |
| `auto_mute_set` | `reason` (string), `active` (bool) | Runtime-only auto-mute reason; never modifies `settings.json`. |
| `health` | | Liveness. |

## 8. Hook (`speak_hook.py`)
- Event `Stop`, registered globally by the plugin.
- Exits immediately if `muted: true` in `settings.json` (avoids parsing transcripts or opening sockets).
- Acts only when `terminationReason` is absent or `NO_TOOL_CALL`.
- Skips subagent turns (`isSubagent`, `is_subagent`, `agentType == "subagent"`, `parentConversationId`, or `/subagents/` in path).
- Reply = last `PLANNER_RESPONSE` step without tool calls; falls back to `transcript_full.jsonl` when `content` is truncated.
- Deduplicates consecutive identical replies via SHA-256 hash stored in `~/.kokoro-tts/last_reply_hash` (saved only after socket call succeeds).
- All exceptions are swallowed so a stopped service never blocks the agent.

## 9. Menu Bar App, Hotkeys & Auto-Mute
- Template (monochrome) SF Symbol; normal = full, muted/auto-muted = faded + slash, service down = faded. Shows live queue depth badge when speaking.
- Carbon global hotkeys require **no Accessibility permissions**: `stop` (`⌃⌥S`), `mute` (`⌃⌥M`), `clipboard` (`⌃⌥V`), `speed_up` (`⌃⌥=`), `speed_down` (`⌃⌥-`). All rebindable live via **Hotkeys** submenu.
- Context auto-mute watchers: `screen_lock` (`NSDistributedNotificationCenter`, default on), `mic` (CoreAudio device-running query, opt-in), and `focus` (best-effort `Assertions.json` reader, opt-in).
- See [PERMISSIONS_AND_SETTINGS.md](PERMISSIONS_AND_SETTINGS.md) for the complete macOS permission matrix and System Settings checklist.

## 10. Failure Modes
| Failure | Behaviour |
|---|---|
| Service down | Hook silent; `launchd` restarts it (throttle 10 s); icon shows faded. |
| Crash leaves socket file | Removed at next start after a failed connect probe. |
| Generation error | Chunk skipped, slot released, error logged. |
| `afplay` fails | Player continues with the next file. |
| Settings / prefs / YAML corrupt or missing | Falls back cleanly to defaults / previous valid cache. |
| Focus assertions file restricted by TCC | Returns `False` silently; never crashes menu bar. |
| Hotkey conflict | Logs warning and keeps previous binding (recorder shows alert). |
| Huge reply | Capped (6,000 chars in full mode). |

## 11. Security
The service listens only on a Unix domain socket with mode `0600` inside a `0700` directory, so only processes running as this user can reach it. There is no TCP port, so web pages and other users cannot connect. All enabled features require zero special macOS permissions.

## 12. Automated Testing
3-layer `pytest` suite (126 passing tests, ~2.3 s, no model load or real audio):
- Pure unit tests: `tests/test_server_units.py`, `tests/test_speak_hook.py`, `tests/test_pronunciations.py`, `tests/test_hotkeys.py`, `tests/test_selection.py`, `tests/test_speed_hotkeys.py`, `tests/test_context_mute.py`.
- Mocked engine & temp Unix socket integration tests: `tests/test_engine_and_socket.py` (FIFO order, `MAX_READY=5` cap, `clear_queue`/`clear_all`, `pause`/`resume`, `history`/`replay`, `0600` socket round trips).
- Manual reboot & 24 h soak checklist: `epics/done/10-tests-and-hardening/CHECKLIST.md`.
