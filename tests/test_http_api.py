import http.client
import json
import stat

import pytest

from kokoro_voice import server


@pytest.fixture
def http_env(tmp_path, monkeypatch):
    """Spin up Kokoro's loopback HTTP server on an ephemeral port with isolated settings."""
    settings_path = tmp_path / "settings.json"
    token_path = tmp_path / "token"
    monkeypatch.setattr(server, "SETTINGS_PATH", settings_path)
    monkeypatch.setattr(server, "TOKEN_PATH", token_path)
    with server.auto_mute_lock:
        server.auto_muted_reasons.clear()

    enqueued = []

    def fake_enqueue(text, voice, speed):
        enqueued.append((text, voice, speed))
        return 1

    monkeypatch.setattr(server, "enqueue", fake_enqueue)

    token = server.load_or_create_token(token_path)
    httpd, thread = server.start_http_server(token, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    try:
        yield {
            "host": "127.0.0.1",
            "port": port,
            "token": token,
            "token_path": token_path,
            "settings_path": settings_path,
            "enqueued": enqueued,
        }
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def _request(host, port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        raw = resp.read()
        data = json.loads(raw) if raw else {}
        return resp.status, dict(resp.getheaders()), data
    finally:
        conn.close()


def test_load_or_create_token_permissions_and_reuse(tmp_path):
    token_path = tmp_path / "nested" / "token"
    token1 = server.load_or_create_token(token_path)
    assert len(token1) >= 32
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(token_path.parent.stat().st_mode) == 0o700

    # Loosen permissions and verify reload tightens them back and keeps same token
    token_path.chmod(0o644)
    token2 = server.load_or_create_token(token_path)
    assert token2 == token1
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600


def test_start_http_server_refuses_non_loopback():
    with pytest.raises(ValueError, match="127.0.0.1"):
        server.start_http_server("dummy", host="0.0.0.0", port=0)


def test_health_requires_valid_bearer_token(http_env):
    host, port, token = http_env["host"], http_env["port"], http_env["token"]

    # Missing header
    status, headers, data = _request(host, port, "GET", "/health")
    assert status == 401
    assert data["ok"] is False
    assert "Access-Control-Allow-Origin" not in headers

    # Wrong token
    status, headers, data = _request(
        host, port, "GET", "/health", headers={"Authorization": "Bearer wrong-token"}
    )
    assert status == 401
    assert data["ok"] is False
    assert "Access-Control-Allow-Origin" not in headers

    # Wrong scheme
    status, headers, data = _request(
        host, port, "GET", "/health", headers={"Authorization": f"Basic {token}"}
    )
    assert status == 401
    assert "Access-Control-Allow-Origin" not in headers

    # Valid token
    status, headers, data = _request(
        host, port, "GET", "/health", headers={"Authorization": f"Bearer {token}"}
    )
    assert status == 200
    assert data == {"ok": True}
    assert "Access-Control-Allow-Origin" not in headers


def test_speak_enqueues_and_respects_mute(http_env):
    host, port, token = http_env["host"], http_env["port"], http_env["token"]
    auth = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    # Unauthenticated POST /speak is rejected
    status, headers, _ = _request(
        host, port, "POST", "/speak", body=json.dumps({"text": "nope"})
    )
    assert status == 401
    assert "Access-Control-Allow-Origin" not in headers
    assert http_env["enqueued"] == []

    # Authenticated POST /speak enqueues
    status, headers, data = _request(
        host,
        port,
        "POST",
        "/speak",
        body=json.dumps({"text": "Hello from Chrome", "source": "extension"}),
        headers=auth,
    )
    assert status == 200
    assert data["ok"] is True
    assert data["status"] == "queued"
    assert "Access-Control-Allow-Origin" not in headers
    assert len(http_env["enqueued"]) == 1
    assert http_env["enqueued"][0][0] == "Hello from Chrome"

    # Global mute is respected when `force` is omitted
    server.save_settings({**server.DEFAULTS, "muted": True})
    status, _, data = _request(
        host,
        port,
        "POST",
        "/speak",
        body=json.dumps({"text": "Should stay silent", "source": "extension"}),
        headers=auth,
    )
    assert status == 200
    assert data["ok"] is True
    assert data["status"] == "muted"
    assert len(http_env["enqueued"]) == 1


def test_speak_rejects_oversized_and_invalid_bodies(http_env):
    host, port, token = http_env["host"], http_env["port"], http_env["token"]
    auth = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    # Oversized body via Content-Length header
    oversized = server.MAX_REQUEST_BYTES + 1
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.putrequest("POST", "/speak")
        conn.putheader("Authorization", f"Bearer {token}")
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(oversized))
        conn.endheaders()
        resp = conn.getresponse()
        data = json.loads(resp.read())
        assert resp.status == 413
        assert data["ok"] is False
        assert "Access-Control-Allow-Origin" not in dict(resp.getheaders())
    finally:
        conn.close()

    # Invalid JSON
    status, _, data = _request(host, port, "POST", "/speak", body="{bad", headers=auth)
    assert status == 400
    assert data["ok"] is False

    # Missing text field
    status, _, data = _request(
        host, port, "POST", "/speak", body=json.dumps({}), headers=auth
    )
    assert status == 400
    assert data["ok"] is False


def test_unexposed_routes_and_options_have_no_cors(http_env):
    host, port, token = http_env["host"], http_env["port"], http_env["token"]
    auth = {"Authorization": f"Bearer {token}"}

    for method, path in [("POST", "/stop"), ("GET", "/queue"), ("POST", "/settings")]:
        status, headers, data = _request(host, port, method, path, headers=auth)
        assert status == 404
        assert data["ok"] is False
        assert "Access-Control-Allow-Origin" not in headers

    status, headers, _ = _request(host, port, "OPTIONS", "/speak")
    assert status == 405
    assert "Access-Control-Allow-Origin" not in headers


def test_unix_dispatch_health_unaffected():
    resp = server.dispatch(json.dumps({"cmd": "health"}).encode())
    assert resp == {"ok": True}
