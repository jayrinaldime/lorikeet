import json

import pytest

import server


@pytest.fixture
def isolated_settings(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(server, "SETTINGS_PATH", path)
    return path


def test_clean_text_strips_markdown_and_links():
    raw = (
        "# Heading\n"
        "Here is `inline_code` and **bold** and *italic*.\n"
        "Check [the docs](https://example.com/a/b) and https://example.org/foo.\n"
        "![alt](img.png)\n"
        "```python\nprint('hi')\n```\n"
    )
    cleaned = server.clean_text(raw)
    assert "inlinecode" in cleaned
    assert "the docs" in cleaned
    assert "https://example.com" not in cleaned
    assert "https://example.org" not in cleaned
    assert "link" in cleaned
    assert "code block omitted." in cleaned
    assert "img.png" not in cleaned
    assert "**" not in cleaned
    assert "print('hi')" not in cleaned


def test_split_chunks_merges_short_and_splits_long():
    # Short sentences merge together
    short = "Hi. Okay. Sure. Yes."
    chunks = server.split_chunks(short, min_len=50, max_len=250)
    assert len(chunks) == 1
    assert chunks[0] == short

    # Long sentence breaks at commas or max_len
    long_sent = ", ".join(f"part number {i} with some extra words" for i in range(15))
    long_chunks = server.split_chunks(long_sent, min_len=50, max_len=120)
    assert len(long_chunks) > 1
    assert all(len(c) <= 180 for c in long_chunks)


def test_pick_text_summary_uses_speak_tag():
    reply = "Long technical explanation.\n\n<speak>Short spoken summary.</speak>"
    assert server.pick_text(reply, "summary") == "Short spoken summary."


def test_pick_text_summary_fallback_truncates_cleanly():
    body = "First sentence here. " + ("Word " * 100)
    picked = server.pick_text(body, "summary")
    assert len(picked) <= server.SUMMARY_FALLBACK_CHARS


def test_pick_text_full_includes_body_and_summary():
    reply = "Main body text.\n\n<speak>Closing summary.</speak>"
    picked = server.pick_text(reply, "full")
    assert "Main body text." in picked
    assert "Closing summary." in picked
    assert "<speak>" not in picked


def test_pick_text_full_truncates_long_body_but_keeps_summary():
    body = "a" * (server.FULL_MAX_CHARS + 500)
    reply = f"{body}\n\n<speak>Keep this.</speak>"
    picked = server.pick_text(reply, "full")
    assert picked.endswith("Keep this.")
    assert len(picked) < len(body)


def test_speed_clamps_and_ignores_invalid():
    assert server._speed(0.1, 1.0) == 0.5
    assert server._speed(5.0, 1.0) == 2.5
    assert server._speed(1.5, 1.0) == 1.5
    assert server._speed("fast", 1.25) == 1.25
    assert server._speed(True, 1.25) == 1.25


def test_settings_load_defaults_and_roundtrip(isolated_settings):
    assert server.load_settings() == server.DEFAULTS

    updated = {**server.DEFAULTS, "voice": "bm_george", "speed": 1.5, "muted": True, "mode": "full"}
    server.save_settings(updated)
    assert server.load_settings() == updated

    isolated_settings.write_text("{not valid json")
    assert server.load_settings() == server.DEFAULTS


def test_dispatch_unknown_and_malformed_requests():
    assert server.dispatch(b"not json")["ok"] is False
    assert server.dispatch(b"[]")["ok"] is False
    assert server.dispatch(b'{"cmd": "nope"}')["ok"] is False
    assert server.dispatch(b'{"cmd": "health"}') == {"ok": True}


def test_dispatch_settings_set_and_muted_reply(isolated_settings, monkeypatch):
    enqueued = []
    monkeypatch.setattr(server, "enqueue", lambda text, voice, speed: enqueued.append((text, voice, speed)) or 1)

    res = server.dispatch(json.dumps({"cmd": "settings_set", "muted": True, "voice": "af_bella", "speed": 1.25}).encode())
    assert res["ok"] is True
    assert res["muted"] is True
    assert res["voice"] == "af_bella"
    assert res["speed"] == 1.25

    reply_res = server.dispatch(json.dumps({"cmd": "reply", "text": "<speak>Hello</speak>"}).encode())
    assert reply_res == {"ok": True, "status": "muted"}
    assert enqueued == []

    # force=True still speaks when muted in current behavior
    forced = server.dispatch(json.dumps({"cmd": "speak", "text": "Forced.", "force": True}).encode())
    assert forced["ok"] is True
    assert forced["status"] == "queued"
    assert len(enqueued) == 1


def test_dispatch_speak_requires_string_text(isolated_settings):
    res = server.dispatch(json.dumps({"cmd": "speak", "text": 123}).encode())
    assert res["ok"] is False
    assert "'text'" in res["error"]


def test_settings_set_muted_true_calls_clear_all(isolated_settings, monkeypatch):
    calls = []
    monkeypatch.setattr(server, "clear_all", lambda: calls.append("clear"))

    res = server.dispatch(json.dumps({"cmd": "settings_set", "muted": True}).encode())
    assert res["ok"] is True
    assert res["muted"] is True
    assert calls == ["clear"]
    assert server.load_settings()["muted"] is True

    res_unmute = server.dispatch(json.dumps({"cmd": "settings_set", "muted": False}).encode())
    assert res_unmute["ok"] is True
    assert res_unmute["muted"] is False
    assert calls == ["clear"]  # not called on unmute
    assert server.load_settings()["muted"] is False


def test_settings_set_muted_true_when_idle_is_noop(isolated_settings):
    server.clear_all()
    res = server.dispatch(json.dumps({"cmd": "settings_set", "muted": True}).encode())
    assert res["ok"] is True
    assert res["muted"] is True
    assert server.load_settings()["muted"] is True
