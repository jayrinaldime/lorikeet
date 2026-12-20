import os
import queue
import stat
import tempfile
import threading
import time

import pytest

from lorikeet import server
from lorikeet.controllers import lorikeet_client


class FakePlayer:
    def __init__(self):
        self.terminated = False
        self.signals = []
        self._done = False

    def poll(self):
        return 0 if self._done else None

    def send_signal(self, sig):
        self.signals.append(sig)

    def terminate(self):
        self.terminated = True
        self._done = True


@pytest.fixture
def clean_engine():
    # Reset global queue/engine state before and after each test
    server.clear_all()
    server.current_player = None
    server.history.clear()
    yield
    server.clear_all()
    server.current_player = None
    server.history.clear()


def test_enqueue_preserves_fifo_order(clean_engine):
    server.enqueue(
        "First sentence is long enough to be its own chunk.", "af_heart", 1.0
    )
    server.enqueue(
        "Second sentence is also long enough to stand alone.", "bm_george", 1.25
    )

    items = list(server.pending)
    assert len(items) == 2
    assert items[0][1].startswith("First sentence")
    assert items[0][2] == "af_heart"
    assert items[1][1].startswith("Second sentence")
    assert items[1][2] == "bm_george"
    assert items[1][3] == 1.25


def test_ready_audio_buffer_caps_at_max_ready(monkeypatch, clean_engine):
    import numpy as np

    generated = 0
    gen_lock = threading.Lock()
    cap_reached = threading.Event()

    def fake_pipeline(_voice):
        def _run(chunk, voice=None, speed=1.0, split_pattern=None):
            nonlocal generated
            with gen_lock:
                generated += 1
                if generated >= server.MAX_READY:
                    cap_reached.set()
            yield (None, None, np.zeros(100, dtype=np.float32))

        return _run

    monkeypatch.setattr(server, "get_pipeline", fake_pipeline)
    stop_ev = threading.Event()
    t = threading.Thread(target=server.producer_loop, args=(stop_ev,), daemon=True)
    t.start()

    try:
        for i in range(server.MAX_READY + 3):
            server.enqueue(
                f"Buffer cap test chunk number {i} with enough words to enqueue.",
                "af_heart",
                1.0,
                record_history=False,
            )

        assert cap_reached.wait(timeout=3)
        # Give producer a brief moment to confirm it blocks at MAX_READY
        time.sleep(0.15)
        assert server.audio_q.qsize() == server.MAX_READY
        with gen_lock:
            assert generated == server.MAX_READY
        assert len(server.pending) >= 2  # remaining chunks stay in pending
    finally:
        stop_ev.set()
        server.clear_all()
        with server.pending_cond:
            server.pending_cond.notify_all()
        t.join(timeout=2)
    assert server.audio_q.empty()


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
    server.enqueue(
        "A queued chunk long enough to avoid any edge issues.", "af_heart", 1.0
    )
    res = server.dispatch(b'{"cmd": "queue"}')
    assert res == {
        "ok": True,
        "pending_chunks": 1,
        "ready_audio": 0,
        "max_ready": server.MAX_READY,
        "paused": False,
    }


def test_clear_queue_preserves_current_player(clean_engine):
    fake = FakePlayer()
    server.current_player = fake

    tf = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tf.write(b"dummy")
    tf.close()

    server.enqueue(
        "Queued chunk to be dropped without stopping playback.", "af_heart", 1.0
    )
    server.slots.acquire()
    server.audio_q.put((server.epoch, tf.name))
    prev_epoch = server.epoch

    res = server.dispatch(b'{"cmd": "clear_queue"}')
    assert res == {"ok": True, "status": "cleared"}
    assert server.epoch == prev_epoch + 1
    assert len(server.pending) == 0
    assert server.audio_q.empty()
    assert fake.terminated is False
    assert not os.path.exists(tf.name)

    # New replies queued afterward work normally
    server.enqueue("Fresh reply after clearing backlog.", "af_heart", 1.0)
    assert len(server.pending) == 1


def test_pause_resume_and_stop_while_paused(clean_engine):
    import signal

    fake = FakePlayer()
    server.current_player = fake

    r1 = server.dispatch(b'{"cmd": "pause"}')
    assert r1 == {"ok": True, "status": "paused", "paused": True, "changed": True}
    assert fake.signals == [signal.SIGSTOP]
    assert not server.pause_event.is_set()

    # Repeated pause is idempotent
    r2 = server.dispatch(b'{"cmd": "pause"}')
    assert r2 == {"ok": True, "status": "paused", "paused": True, "changed": False}
    assert fake.signals == [signal.SIGSTOP]

    r3 = server.dispatch(b'{"cmd": "resume"}')
    assert r3 == {"ok": True, "status": "resumed", "paused": False, "changed": True}
    assert fake.signals == [signal.SIGSTOP, signal.SIGCONT]
    assert server.pause_event.is_set()

    # Repeated resume is idempotent
    r4 = server.dispatch(b'{"cmd": "resume"}')
    assert r4 == {"ok": True, "status": "resumed", "paused": False, "changed": False}
    assert fake.signals == [signal.SIGSTOP, signal.SIGCONT]

    # Toggle pause, then stop -> sends SIGCONT before terminate and clears paused
    r5 = server.dispatch(b'{"cmd": "toggle_pause"}')
    assert r5 == {"ok": True, "status": "paused", "paused": True}
    server.clear_all()
    assert server.paused is False
    assert server.pause_event.is_set()
    assert fake.signals[-1] == signal.SIGCONT
    assert fake.terminated is True


def test_history_and_replay_commands(tmp_path, monkeypatch, clean_engine):
    import json

    monkeypatch.setattr(server, "SETTINGS_PATH", tmp_path / "settings.json")

    # Empty history returns clean empty status
    assert server.dispatch(b'{"cmd": "replay"}') == {"ok": True, "status": "empty"}
    assert server.dispatch(b'{"cmd": "history"}') == {"ok": True, "items": []}

    server.enqueue("First spoken reply for history testing.", "af_heart", 1.0)
    server.enqueue(
        "Second spoken reply first sentence. Second spoken reply second sentence that is long enough to split cleanly.",
        "af_heart",
        1.0,
    )
    server.clear_queue()  # simulate finished speaking

    hist = server.dispatch(b'{"cmd": "history"}')
    assert hist["ok"] is True
    assert len(hist["items"]) == 2
    assert hist["items"][0]["index"] == 0
    assert "Second spoken reply" in hist["items"][0]["preview"]
    assert hist["items"][1]["index"] == 1
    assert "First spoken reply" in hist["items"][1]["preview"]

    # Replay most recent (does not duplicate history)
    r = server.dispatch(b'{"cmd": "replay"}')
    assert r["ok"] is True
    assert r["status"] == "replaying"
    assert r["index"] == 0
    assert len(server.history) == 2
    assert len(server.pending) == r["chunks"]

    # Replay older entry by index with interrupt=True
    r2 = server.dispatch(
        json.dumps({"cmd": "replay", "index": 1, "interrupt": True}).encode()
    )
    assert r2["ok"] is True
    assert r2["status"] == "replaying"
    assert r2["index"] == 1
    assert len(server.pending) == 1
    assert "First spoken reply" in server.pending[0][1]

    # Out-of-range index returns error
    bad = server.dispatch(json.dumps({"cmd": "replay", "index": 5}).encode())
    assert bad["ok"] is False
    assert "out of range" in bad["error"]


def test_temp_unix_socket_roundtrip(tmp_path, monkeypatch, clean_engine):
    from pathlib import Path

    settings_path = tmp_path / "settings.json"
    monkeypatch.setattr(server, "SETTINGS_PATH", settings_path)
    # macOS limits AF_UNIX socket paths to 104 bytes, so use a short temp dir.
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="kt_") as sock_dir:
        sock_path = Path(sock_dir) / "k.sock"
        monkeypatch.setattr(lorikeet_client, "SOCKET_PATH", str(sock_path))

        srv = server.bind(sock_path)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            # Socket permissions must be owner-only (0600)
            mode = stat.S_IMODE(sock_path.stat().st_mode)
            assert mode == 0o600

            assert lorikeet_client.call("health")["ok"] is True
            s = lorikeet_client.call("settings_set", voice="bf_emma", speed=1.5)
            assert s["voice"] == "bf_emma"
            assert s["speed"] == 1.5

            q = lorikeet_client.call(
                "speak", text="Hello from the socket integration test."
            )
            assert q["status"] == "queued"
            assert lorikeet_client.call("queue")["pending_chunks"] == 1

            stopped = lorikeet_client.call("stop")
            assert stopped["status"] == "stopped"
            assert lorikeet_client.call("queue")["pending_chunks"] == 0

            with pytest.raises(lorikeet_client.ServiceError):
                lorikeet_client.call("unknown_cmd")
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=2)
