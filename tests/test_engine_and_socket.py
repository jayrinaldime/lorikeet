import os
import queue
import stat
import tempfile
import threading
import time

import pytest

import kokoro_client
import server


class FakePlayer:
    def __init__(self):
        self.terminated = False
        self._done = False

    def poll(self):
        return 0 if self._done else None

    def terminate(self):
        self.terminated = True
        self._done = True


@pytest.fixture
def clean_engine():
    # Reset global queue/engine state before and after each test
    server.clear_all()
    server.current_player = None
    yield
    server.clear_all()
    server.current_player = None


def test_enqueue_preserves_fifo_order(clean_engine):
    server.enqueue("First sentence is long enough to be its own chunk.", "af_heart", 1.0)
    server.enqueue("Second sentence is also long enough to stand alone.", "bm_george", 1.25)

    items = list(server.pending)
    assert len(items) == 2
    assert items[0][1].startswith("First sentence")
    assert items[0][2] == "af_heart"
    assert items[1][1].startswith("Second sentence")
    assert items[1][2] == "bm_george"
    assert items[1][3] == 1.25


def test_clear_all_stops_player_clears_queues_and_deletes_temp_files(clean_engine):
    fake = FakePlayer()
    server.current_player = fake

    tf = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tf.write(b"dummy")
    tf.close()
    assert os.path.exists(tf.name)

    server.enqueue("Pending text chunk that should be wiped cleanly.", "af_heart", 1.0)
    server.slots.acquire()
    server.audio_q.put((server.epoch, tf.name))
    prev_epoch = server.epoch

    server.clear_all()

    assert server.epoch == prev_epoch + 1
    assert len(server.pending) == 0
    assert server.audio_q.empty()
    assert fake.terminated is True
    assert not os.path.exists(tf.name)
    # All MAX_READY slots should be free again
    acquired = [server.slots.acquire(blocking=False) for _ in range(server.MAX_READY)]
    assert all(acquired)
    for _ in acquired:
        server.slots.release()


def test_queue_command_reports_counts(clean_engine):
    server.enqueue("A queued chunk long enough to avoid any edge issues.", "af_heart", 1.0)
    res = server.dispatch(b'{"cmd": "queue"}')
    assert res == {"ok": True, "pending_chunks": 1, "ready_audio": 0, "max_ready": server.MAX_READY}


def test_temp_unix_socket_roundtrip(tmp_path, monkeypatch, clean_engine):
    from pathlib import Path

    settings_path = tmp_path / "settings.json"
    monkeypatch.setattr(server, "SETTINGS_PATH", settings_path)
    # macOS limits AF_UNIX socket paths to 104 bytes, so use a short temp dir.
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="kt_") as sock_dir:
        sock_path = Path(sock_dir) / "k.sock"
        monkeypatch.setattr(kokoro_client, "SOCKET_PATH", str(sock_path))

        srv = server.bind(sock_path)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            # Socket permissions must be owner-only (0600)
            mode = stat.S_IMODE(sock_path.stat().st_mode)
            assert mode == 0o600

            assert kokoro_client.call("health")["ok"] is True
            s = kokoro_client.call("settings_set", voice="bf_emma", speed=1.5)
            assert s["voice"] == "bf_emma"
            assert s["speed"] == 1.5

            q = kokoro_client.call("speak", text="Hello from the socket integration test.")
            assert q["status"] == "queued"
            assert kokoro_client.call("queue")["pending_chunks"] == 1

            stopped = kokoro_client.call("stop")
            assert stopped["status"] == "stopped"
            assert kokoro_client.call("queue")["pending_chunks"] == 0

            with pytest.raises(kokoro_client.ServiceError):
                kokoro_client.call("unknown_cmd")
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=2)
