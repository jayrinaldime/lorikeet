# Chrome Extension (Read Web Pages Aloud)

- **Status:** Planned
- **Priority:** Medium

## Problem / Goal
Read the web page you're viewing (or highlighted text) aloud using the local Kokoro TTS service, right from Chrome.

## Summary
- Add a minimal stdlib `ThreadingHTTPServer` daemon thread to [`server.py`](../server.py) bound strictly to `127.0.0.1:<port>` with Bearer token auth (`~/.kokoro-tts/token`, `0600`) and no permissive CORS.
- Expose `POST /speak` and `GET /health` only (stop/mute/voice/speed remain in the menu bar and `kokoro` CLI over the Unix socket).
- Add a Manifest V3 extension under `extension/` with **Read Selection**, **Read Page**, right-click context menus, and a popup for token/port setup.
- Add `kokoro token` / `kokoro token --rotate` in [`deploy/kokoro`](../deploy/kokoro) and token generation in [`deploy/install.sh`](../deploy/install.sh).

## Full Plan
See the detailed architecture, security model, and verification checklist in [`docs/CHROME_EXTENSION_PLAN.md`](../docs/CHROME_EXTENSION_PLAN.md).

## Open Questions
- Default port (`18765`?)
- Bundle `@mozilla/readability` vs. simple `<article>`/`<main>`/`innerText` extraction?
- Should explicit clicks in Chrome pass `force: true` or respect the global mute switch?
