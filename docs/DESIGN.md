# Design: Kokoro Voice for Antigravity

Companion to [PRD.md](PRD.md). Describes the system as built. Updated 2026-12-13 (HTTP replaced by a Unix socket).

## 1. Architecture

```mermaid
flowchart LR
    IDE["Antigravity agent"] -- "Stop hook (JSON on stdin)" --> Hook["speak_hook.py"]
    Hook -- "read last reply" --> TR[("transcript.jsonl")]
    Hook -- "reply (full text)" --> API
    subgraph Svc["kokoro-tts service (launchd, ~/.kokoro-tts/kokoro.sock)"]
      API["socket server (JSON lines)"] --> Pick["pick_text(mode)"]
      Pick --> Pending[["pending text chunks"]]
      Pending --> Prod["producer thread (Kokoro)"]
      Prod -- "needs a free slot (max 5)" --> Ready[["ready audio files"]]
      Ready --> Player["player thread (afplay)"]
      API --- Cfg[("~/.kokoro-tts/settings.json")]
    end
    Bar["menubar.py (launchd)"] -- "socket" --> API
    CLI["kokoro command"] -- "socket / launchctl" --> API
    User["User"] --> Bar
    User --> CLI
```

## 2. Components

| Component | File | Role |
|---|---|---|
| Service | `server.py` | Model, queue engine, Unix-socket server. Run as `python server.py`. |
| Client | `kokoro_client.py` | Standard-library client shared by hook, menu bar and CLI; also a small command-line tool. |
| Hook | `speak_hook.py` | On `Stop`: read final reply from the transcript, send it as `reply`. Exits fast, fails silent. |
| Menu bar app | `menubar.py` | rumps app; status, mute, mode, speed, voice, icon picker, stop, restart. Polls the service every 3 s. |
| CLI | `deploy/kokoro` | Wraps `launchctl` and `kokoro_client.py`. |
| Plugin | `deploy/plugin/` | `plugin.json`, `hooks.json` (Stop hook), `rules/AGENTS.md` (asks the agent for a `<speak>` summary). |
| LaunchAgents | `deploy/*.plist` | `com.user.kokoro-tts`, `com.user.kokoro-menubar` (`RunAtLoad`, `KeepAlive`). |
| Installer | `deploy/install.sh` | Deploys runtime, voices, LaunchAgents, plugin, CLI. Idempotent. |

## 3. Deployment layout
Repo (source) → `install.sh` → `~/.local/share/kokoro-tts/` (copies of `server.py`, `kokoro_client.py`, `speak_hook.py`, `menubar.py`, `pyproject.toml`, `uv.lock`, `kokoro`, and a uv-managed Python 3.12 venv). The plugin's `hooks.json` is generated with absolute paths into this runtime. Per-user LaunchAgents (not system daemons) so `afplay` and the menu bar have a GUI session.

Dependencies: `kokoro`, `soundfile`, `numpy`, `rumps`, and the spaCy model `en-core-web-sm` as a direct wheel (kokoro would otherwise try `pip install` it at startup, which fails in a uv venv). All voices are pre-downloaded at install time.

## 4. Choosing what to speak

The `reply` command (`{"cmd":"reply","text":...}`) receives the full reply. The saved `mode` decides:

| Mode | Text |
|---|---|
| `summary` | Content of the first `<speak>…</speak>`; if absent, the first ~300 characters of the cleaned reply, cut at a sentence end when possible. |
| `full` | The reply minus the `<speak>` block, capped at 6,000 characters. |

Muted → nothing is queued. Text is then cleaned (`clean_text`): fenced code → "code block omitted", inline code/links/emphasis/tables stripped, URLs → "link".

## 5. Queue engine

State: `pending` (deque of `(epoch, text chunk, voice, speed)`), `audio_q` (finished WAV paths), `slots = Semaphore(5)`, `epoch` counter.

```mermaid
sequenceDiagram
    participant H as Hook
    participant A as Service
    participant P as Producer
    participant Q as audio_q
    participant L as Player
    H->>A: reply(text)
    A->>A: pick_text, clean, split into chunks, append to pending
    loop while pending is not empty
      P->>P: slots.acquire() (blocks while 5 are ready)
      P->>P: Kokoro generates one chunk
      P->>Q: put(wav)
    end
    L->>Q: get()
    L->>P: slots.release() (buffer 5→4, producer resumes)
    L->>L: afplay wav, then delete it
```

- **No interruption**: requests only append; order is FIFO across all requests.
- **Lazy**: text stays text until a slot is free; at most 5 WAV files on disk.
- **Chunking** (`split_chunks`): split at sentence ends, merge pieces < 50 chars, break pieces > 250 chars at commas.
- **Stop/skip**: `epoch += 1`, clear `pending`, terminate the player, delete queued WAVs and release their slots. Items from older epochs are discarded by both threads.
- Voice and speed are fixed per request when it is enqueued.
- Two language pipelines (American `a`, British `b`) are created lazily and share model weights.

## 6. Protocol (Unix socket, newline-delimited JSON)

Socket: `~/.kokoro-tts/kokoro.sock` (override with `KOKORO_SOCK`), mode `0600`, directory `0700`. One JSON object per line in each direction; a connection may carry several requests. Request: `{"cmd": "<name>", ...args}`. Response: `{"ok": true, ...result}` or `{"ok": false, "error": "..."}`. Requests over 1 MB are rejected; idle connections close after 10 s.

| Command | Args | Purpose |
|---|---|---|
| `reply` | `text` | Hook entry: full reply, mode decides what is spoken. |
| `speak` | `text`, optional `voice`, `speed`, `force` (ignore mute) | Speak given text (queued). |
| `stop` | | Stop audio and clear everything. |
| `settings_get` | | `voice`, `speed`, `muted`, `mode`, plus `voices`. |
| `settings_set` | any of `voice`, `speed` (clamped 0.5–2.5), `muted`, `mode` | Persisted; returns the new settings. Invalid values are ignored. |
| `queue` | | `pending_chunks`, `ready_audio`, `max_ready`. |
| `health` | | Liveness. |

Startup: load and warm the model, remove a stale socket (refuse to start if another server answers on it), bind with umask `0177`, start the threads, serve. SIGTERM: close the server, stop `afplay`, remove the socket if it is still ours.

## 7. Hook
- Event `Stop`, registered globally by the plugin.
- Acts only when `terminationReason` is absent or `NO_TOOL_CALL`.
- Reply = last `PLANNER_RESPONSE` step without tool calls in `transcriptPath`.
- `kokoro_client.call("reply", timeout=2)`; every exception swallowed, so a stopped service never affects the agent.
- Not yet implemented: skipping subagent turns, de-duplicating identical replies.

## 8. Menu bar app
- Status item shows a template (monochrome) SF Symbol that follows light/dark mode. Normal = full icon; muted = faded + slash; service down = faded.
- Icon choice (10 symbols; default `mouth.fill`) stored in `~/.kokoro-tts/menubar.json`.
- Menu items send the same socket commands as the CLI; refresh every 3 s.
- Picking a voice also plays a short sample.

## 9. Failure modes
| Failure | Behaviour |
|---|---|
| Service down | Hook silent; launchd restarts it (throttle 10 s); icon shows faded. |
| Crash leaves socket file | Removed at next start after a failed connect probe. |
| Generation error | Chunk skipped, slot released, error logged. |
| `afplay` fails | Player continues with the next file. |
| Settings file corrupt/missing | Defaults. |
| Huge reply | Capped (6,000 chars in full mode). |
| Icon app crash | launchd restarts it. |

## 10. Security
The service listens only on a Unix domain socket with mode `0600` inside a `0700` directory, so only processes running as this user can reach it. There is no TCP port, so web pages and other users cannot connect. No authentication beyond file permissions (same-user processes are trusted). The HTTP API on `127.0.0.1:8000` was removed on 2026-12-13.

## 11. Alternatives considered
- **MCP "speak" tool**: needs the agent to decide to call it; not automatic.
- **Speak every model step (PostInvocation)**: noisy, reads tool narration.
- **In-process playback (sounddevice)** instead of `afplay`: lower latency, cleaner stop; deferred.
- **Merge menu bar into the service**: couples crashes; kept separate.
- **No daemon (load model per reply)**: ~4 s load every time; rejected.

## 12. Testing done
- Queue: two overlapping requests keep order; `ready_audio` never exceeds 5; refills at 4 (observed via `queue` and logs).
- Socket: error replies, permissions, no TCP listener, second instance refused, SIGTERM cleanup, stale-socket recovery after `kill -9`.
- Hook: simulated Stop payload against the real transcript; real turns heard in multiple workspaces.
- Service: survives reinstall/restart; spaCy-model startup failure found and fixed.
- Menu bar: icon visible, template rendering, picker works.
- Missing: automated unit tests (`clean_text`, `split_chunks`, `pick_text`), 24 h soak, reboot test.
