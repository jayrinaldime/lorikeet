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
    assert data["ok"] is True
    assert {
        "queue_depth",
        "playing",
        "paused",
        "muted",
        "stop_epoch",
        "current_item_id",
        "current_chunk_index",
        "current_text",
    }.issubset(data.keys())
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
    assert resp["ok"] is True
    assert "queue_depth" in resp
    assert "stop_epoch" in resp


def test_health_reports_queue_playing_stop_and_mute(http_env, monkeypatch):
    host, port, token = http_env["host"], http_env["port"], http_env["token"]
    auth = {"Authorization": f"Bearer {token}"}

    server.clear_all()
    _, _, idle = _request(host, port, "GET", "/health", headers=auth)
    assert idle["ok"] is True
    assert idle["playing"] is False
    assert idle["muted"] is False
    assert idle["queue_depth"] == 0
    assert idle["current_item_id"] is None
    assert idle["current_chunk_index"] is None
    assert idle["current_text"] is None
    start_epoch = idle["stop_epoch"]

    # Simulate queued chunk + active player metadata
    class _FakeRunningPlayer:
        def __init__(self):
            self.stopped = False

        def poll(self):
            return -15 if self.stopped else None

        def terminate(self):
            self.stopped = True

    server.pending.append(
        (
            server.epoch,
            "spoken",
            "af_heart",
            1.0,
            {"item_id": "t1_abc", "chunk_index": 1, "text": "Hello world."},
        )
    )
    with server.play_lock:
        monkeypatch.setattr(server, "current_player", _FakeRunningPlayer())
        monkeypatch.setattr(
            server,
            "current_meta",
            {"item_id": "t1_abc", "chunk_index": 0, "text": "First sentence."},
        )

    _, _, active = _request(host, port, "GET", "/health", headers=auth)
    assert active["playing"] is True
    assert active["queue_depth"] == 1
    assert active["current_item_id"] == "t1_abc"
    assert active["current_chunk_index"] == 0
    assert active["current_text"] == "First sentence."

    # Stop bumps stop_epoch and clears queue + current highlight metadata
    server.cmd_stop({})
    _, _, stopped = _request(host, port, "GET", "/health", headers=auth)
    assert stopped["stop_epoch"] == start_epoch + 1
    assert stopped["queue_depth"] == 0
    assert stopped["playing"] is False
    assert stopped["current_item_id"] is None
    assert stopped["current_text"] is None

    # Muting bumps stop_epoch and sets muted=True
    server.cmd_settings_set({"muted": True})
    _, _, muted = _request(host, port, "GET", "/health", headers=auth)
    assert muted["muted"] is True
    assert muted["stop_epoch"] == start_epoch + 2


def test_speak_forwards_optional_item_id(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    token_path = tmp_path / "token"
    monkeypatch.setattr(server, "SETTINGS_PATH", settings_path)
    monkeypatch.setattr(server, "TOKEN_PATH", token_path)
    with server.auto_mute_lock:
        server.auto_muted_reasons.clear()

    token = server.load_or_create_token(token_path)
    httpd, thread = server.start_http_server(token, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    auth = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    try:
        server.clear_all()
        status, _, data = _request(
            "127.0.0.1",
            port,
            "POST",
            "/speak",
            body=json.dumps(
                {
                    "text": "Check the API docs carefully. They explain every option clearly.",
                    "source": "extension",
                    "item_id": "t1_xyz",
                }
            ),
            headers=auth,
        )
        assert status == 200
        assert data["ok"] is True
        assert data["chunks"] >= 1
        assert len(server.pending) >= 1
        ep, spoken, _voice, _speed, meta = server.pending[0]
        assert ep == server.epoch
        assert meta["item_id"] == "t1_xyz"
        assert meta["chunk_index"] == 0
        assert "API" in meta["text"]
        assert isinstance(spoken, str) and len(spoken) > 0
    finally:
        server.clear_all()
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)
