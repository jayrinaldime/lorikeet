# Story 15.01: Loopback HTTP Listener with Bearer Token Auth

## Story
As a security-conscious user, I want the Chrome extension to talk to `server.py` over `127.0.0.1` with strict Bearer token authentication and no open CORS.

## Scope / Technical Notes
- File: [`server.py`](../../../../server.py)
- Generate/load 32-byte token in `~/.kokoro-tts/token` (`0600`).
- Run stdlib `ThreadingHTTPServer` as a daemon thread alongside the Unix socket.
- Validate `Authorization: Bearer <token>` using `hmac.compare_digest`.
- Expose only `POST /speak` and `GET /health`. Enforce `MAX_REQUEST_BYTES`.

## Acceptance Criteria
- [x] Binds strictly to `127.0.0.1` (never `0.0.0.0`).
- [x] Missing/invalid token returns `401 Unauthorized`.
- [x] Never returns `Access-Control-Allow-Origin: *`.
- [x] Shuts down cleanly on `SIGTERM` / `SIGINT`.

## Tests
- Automated HTTP tests in `tests/test_http_api.py`.
