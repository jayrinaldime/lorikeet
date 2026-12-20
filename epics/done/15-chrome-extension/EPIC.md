# Epic 15: Chrome Extension (Read Web Pages Aloud)

- **Status:** Done
- **Priority:** Medium
- **Phase:** 3
- **Roadmap:** [`roadmap/done/chrome-extension.md`](../../../roadmap/done/chrome-extension.md)
- **Full Spec:** [`docs/CHROME_EXTENSION_PLAN.md`](../../../docs/CHROME_EXTENSION_PLAN.md)
- **Dependencies:** [Epic 04](../04-pronunciation-dictionary/EPIC.md), [Epic 10](../10-tests-and-hardening/EPIC.md)

## Goal
Read full web pages/articles (or selected text) aloud from Chrome via a secure loopback-only HTTP listener inside `server.py` and a Manifest V3 extension under `extension/`.

## Technical Design
- See [`docs/CHROME_EXTENSION_PLAN.md`](../../docs/CHROME_EXTENSION_PLAN.md) for the complete architecture and security model:
  - `127.0.0.1:<port>` only (default `18765`), `Authorization: Bearer <token>` (`~/.kokoro-tts/token`, `0600`), `hmac.compare_digest`, no permissive CORS, `MAX_REQUEST_BYTES` limit.
  - Endpoints: `POST /speak` and `GET /health` only (controls stay in menu bar / Unix socket).
  - MV3 extension under `extension/` with `manifest.json`, `background.js`, `extract.js`, popup UI, and optional Readability.js.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-http-listener-and-token-auth.md) | Add loopback HTTP listener with Bearer token auth in `server.py` | `server.py` |
| [02](stories/02-cli-token-and-installer.md) | Add `kokoro token [--rotate]` and token creation in `install.sh` | `deploy/kokoro`, `deploy/install.sh` |
| [03](stories/03-mv3-extension-core-and-popup.md) | Build MV3 extension (`manifest.json`, extractor, context menus, popup) | `extension/` |
| [04](stories/04-http-security-tests-and-docs.md) | Add HTTP auth/CORS tests and README setup docs | `tests/`, `README.md` |

## Testing Plan
- **Automated (`pytest`):** Missing/bad token → `401`; valid token → `200`; no `Access-Control-Allow-Origin` header; oversized body rejected; Unix socket clients unaffected.
- **Manual smoke checklist:** Load `extension/` unpacked in Chrome, paste token, test Read Selection & Read Page, stop via hotkey/menu bar.
