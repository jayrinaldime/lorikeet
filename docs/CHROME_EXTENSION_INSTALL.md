# Installing the Kokoro Voice Chrome Extension

Read selected text or full web articles aloud in Google Chrome using your local Kokoro TTS service.

## Prerequisites

- macOS with Kokoro Voice installed and running (`kokoro status` shows the service is healthy).
- Google Chrome (or another Chromium-based browser that supports Manifest V3 extensions).

If you haven't installed or updated the background service yet:

```bash
./deploy/install.sh
```

Wait ~10 seconds for the model to load and the loopback HTTP listener (`http://127.0.0.1:18765`) to start.

## 1. Load the Extension in Chrome

1. Open Chrome and navigate to:
   ```text
   chrome://extensions
   ```
2. Toggle **Developer mode** **ON** (top-right corner).
3. Click **Load unpacked** (top-left).
4. Select the **`extension/`** folder inside this repository:
   ```text
   /Volumes/Untitled/project/tts_test/extension
   ```
5. *(Optional)* Click the puzzle-piece **Extensions** icon in Chrome's toolbar and **pin** **Kokoro Voice Reader** for quick access.

## 2. Get Your API Token

The extension authenticates to `127.0.0.1:18765` using a private Bearer token stored at `~/.kokoro-tts/token` (`0600` permissions).

In Terminal, run:

```bash
kokoro token
```

Copy the printed token string.

## 3. Configure the Extension

1. Click the **Kokoro Voice** icon in Chrome's toolbar.
2. Paste your token into the **API Token** field.
3. Leave **Port** set to `18765` (unless you changed `KOKORO_HTTP_PORT`).
4. Click **Save & check**.
5. The status badge in the top-right should turn green and read **Connected**.

> Token and port settings are stored locally in `chrome.storage.local` and never leave your Mac.

## 4. Using the Extension

- **Toolbar popup:**
  - **Read selection** — speaks the highlighted text on the active tab.
  - **Read page** — extracts the main article content (stripping navbars, headers, footers, sidebars, ads, and forms) and speaks it.
- **Right-click context menu:**
  - Select text → right-click → **Read selection with Kokoro**.
  - Anywhere on a page → right-click → **Read page with Kokoro**.
- **Playback controls:** Stopping (`⌃⌥S`), muting (`⌃⌥M`), pause/resume, rewind, voice, and speed stay in the macOS menu bar icon and `kokoro` CLI.
- **Mute behavior:** Chrome respects the global mute switch. If Kokoro is muted (manually or via auto-mute), nothing is spoken and the popup displays *"Kokoro is muted — nothing spoken."*
- **Per-source voice (optional):** Set a dedicated voice for Chrome in `~/.kokoro-tts/settings.json` using the `extension` source:
  ```bash
  kokoro settings_set '{"voice_sources":{"extension":"bf_emma"}}'
  ```

## Updating or Rotating the Token

- **After editing files in `extension/`:** Open `chrome://extensions` and click the **↻ Reload** icon on the **Kokoro Voice Reader** card.
- **Rotate the API token** (immediately invalidates the old token after restart):
  ```bash
  kokoro token --rotate
  ```
  Then paste the new token into the extension popup and click **Save & check**.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Badge says **Offline** | Confirm the service is running (`kokoro status` / `kokoro restart`). Check `~/Library/Logs/kokoro-tts.log` for `http listening on http://127.0.0.1:18765`. |
| Badge says **Unauthorized** | Re-copy the current token via `kokoro token`, paste it into the popup, and click **Save & check**. |
| **"Cannot read this page"** | Chrome blocks extensions on internal pages (`chrome://`, Chrome Web Store, etc.). Try a regular `http://` or `https://` web page. |
| **"Kokoro is muted — nothing spoken."** | Unmute from the menu bar icon, press `⌃⌥M`, or run `kokoro unmute`. |
| Custom port | Set `KOKORO_HTTP_PORT` for the service and enter the same port in the extension popup. |

## Security Notes

- The HTTP listener binds strictly to `127.0.0.1` (never `0.0.0.0`).
- Every request requires `Authorization: Bearer <token>` verified with constant-time comparison (`hmac.compare_digest`).
- No permissive CORS headers (`Access-Control-Allow-Origin`) are returned, so ordinary web pages cannot call the local service.
- Only `GET /health` and `POST /speak` are exposed over HTTP.
