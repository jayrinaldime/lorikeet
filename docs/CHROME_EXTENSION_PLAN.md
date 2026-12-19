# Chrome Extension Plan

Read the web page you're viewing (or selected text) aloud using the local Kokoro TTS service.

## Architecture

```
Chrome Extension (popup / service worker)
    │  HTTP POST/GET to http://127.0.0.1:<port>
    │  Header: Authorization: Bearer <token>
    ▼
server.py (stdlib ThreadingHTTPServer thread alongside kokoro.sock)
    │  validates token → calls existing dispatch() / COMMANDS
    ▼
Kokoro queue engine → afplay
```

- **Keep the Unix socket (`~/.kokoro-tts/kokoro.sock`) unchanged** for the Antigravity hook, menu bar app, and `kokoro` CLI.
- **Add a minimal stdlib HTTP listener** (`http.server.ThreadingHTTPServer`) as a daemon thread inside [server.py](file:///Volumes/Untitled/project/tts_test/server.py). No extra dependencies (no FastAPI/uvicorn) and no extra LaunchAgent.
- Keep the HTTP surface strictly minimal (enqueue only). Stopping playback and changing voice/speed/mute stay in the menu bar app and `kokoro` CLI over the Unix socket.

## Security Model

1. **Loopback only:** Bind strictly to `127.0.0.1:<port>` (default e.g. `18765`, configurable via env/settings). Never bind `0.0.0.0`.
2. **API token authentication:**
   - Generate a 32-byte random hex/base64 token (`secrets.token_urlsafe(32)`) on first run or install.
   - Store in `~/.kokoro-tts/token` with permissions `0600` (directory `0700`).
   - Require `Authorization: Bearer <token>` on every endpoint, validated with `hmac.compare_digest`. Missing or invalid token returns `401 Unauthorized`.
3. **No permissive CORS:**
   - Do **not** set `Access-Control-Allow-Origin: *`.
   - The Chrome extension sends requests from its background service worker / popup with `"host_permissions": ["http://127.0.0.1/*"]`, which bypasses CORS without opening the server to arbitrary web pages.
4. **Request size limit:** Enforce `MAX_REQUEST_BYTES` on HTTP request bodies, matching the Unix socket handler.

## HTTP API

All endpoints require `Authorization: Bearer <token>` and return JSON (`{"ok": true, ...}` or `{"ok": false, "error": "..."}`).

| Method & Path | Maps to | Request body | Purpose |
|---|---|---|---|
| `POST /speak` | `cmd_speak` | `{"text": "...", "force"?}` | Enqueue text to be spoken |
| `GET /health` | `cmd_health` | — | Verify connection & token validity |

Intentionally omitted for v1: `/stop`, `/queue`, and `/settings` (handled by the menu bar icon and `kokoro` CLI over the Unix socket).

## Chrome Extension (`extension/`)

Manifest V3 extension stored in `extension/` at the repo root (loaded unpacked via `chrome://extensions`).

### Layout

| File | Purpose |
|---|---|
| `extension/manifest.json` | MV3 manifest (`activeTab`, `scripting`, `storage`, `contextMenus`; `host_permissions`: `http://127.0.0.1/*`) |
| `extension/background.js` | Service worker: HTTP client, context menus ("Read selection with Kokoro", "Read page with Kokoro"), keyboard shortcuts |
| `extension/extract.js` | Injected script to extract selected text or clean article content from the active tab |
| `extension/popup.html` / `popup.js` / `popup.css` | Toolbar popup UI |
| `extension/lib/Readability.js` *(optional)* | Mozilla Readability for stripping navbars, ads, and footers on article pages |

### Features (v1)

- **Read Selection:** If text is highlighted on the page, enqueue the selection via `POST /speak`.
- **Read Page:** Extract the main article/body text (via Readability or `<article>`/`<main>` fallback, then `document.body.innerText`) and enqueue it via `POST /speak`.
- **Context menu:** Right-click menu for "Read selection with Kokoro" and "Read page with Kokoro".
- **Connection setup:** Simple input in the popup to save the API token (and port, defaulted) in `chrome.storage.local`, with a basic status check (`GET /health`).

Playback controls (stop, mute, voice, speed) continue to live in the macOS menu bar icon and `kokoro` CLI.

## CLI & Installer Updates

- [deploy/install.sh](file:///Volumes/Untitled/project/tts_test/deploy/install.sh): Create `~/.kokoro-tts/token` (`0600`) if it does not already exist.
- [deploy/kokoro](file:///Volumes/Untitled/project/tts_test/deploy/kokoro): Add `kokoro token` (print token for easy copy/paste into the extension) and `kokoro token --rotate` (regenerate token and restart service).

## Implementation Steps

1. **Server HTTP layer (`server.py`):**
   - Add token load/generate helper (`~/.kokoro-tts/token`, `0600`).
   - Add `ThreadingHTTPServer` thread bound to `127.0.0.1:<port>` with Bearer token validation and `POST /speak` + `GET /health`.
   - Ensure clean shutdown on `SIGTERM` / `SIGINT`.
2. **CLI & installer (`deploy/kokoro`, `deploy/install.sh`):**
   - Add `kokoro token` / `kokoro token --rotate`.
   - Ensure installer creates `~/.kokoro-tts/token` and redeploys `server.py`.
3. **Chrome extension (`extension/`):**
   - Create `manifest.json`, `background.js`, `extract.js`, and popup UI.
   - Add context menu actions and token/port configuration UI.
4. **Docs (`README.md`):**
   - Document how to load the unpacked extension, get the token via `kokoro token`, and update the security note.

## Verification

- **Auth checks:** `curl` without header or with wrong token returns `401`; valid Bearer token to `GET /health` returns `200 {"ok": true}`.
- **CORS check:** Verify no `Access-Control-Allow-Origin` header is returned.
- **Regression:** Existing Unix socket clients (`kokoro status`, menu bar app, Antigravity `speak_hook.py`) continue working unchanged.
- **Extension end-to-end:** Load `extension/` in Chrome, enter token, test Read Selection and Read Page on an article, and verify stopping via the menu bar icon / `kokoro skip`.

## Open Questions

1. **Port number:** Default to `18765` (less likely to clash with dev servers than `8000` or `8765`)?
2. **Content extraction:** Bundle `@mozilla/readability` (~80 KB, much cleaner article extraction) or start with a simple `<article>`/`<main>`/`innerText` extractor?
3. **Mute behavior:** Should explicit clicks in Chrome pass `force: true` (speak even if Antigravity replies are muted in the menu bar), or respect the global mute switch?
