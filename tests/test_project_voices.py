"""Unit and integration tests for per-project and per-browser voices (Epic 21)."""

import http.client
import io
import json
import os
from pathlib import Path
from unittest.mock import patch

from lorikeet import server, speak_hook
from lorikeet.models.settings import (
    DEFAULTS,
    ENGLISH_VOICES_INTERLEAVED,
    JA_VOICES,
    ZH_VOICES,
    assign_project_voice,
    normalize_project_path,
    resolve_voice,
)
from lorikeet.views.settings_window import (
    collect_project_rows,
    format_project_path,
)


def test_normalize_project_path(tmp_path):
    proj = tmp_path / "my_app"
    proj.mkdir()
    real = os.path.realpath(str(proj))

    assert normalize_project_path(str(proj) + "/") == real
    assert normalize_project_path(f"  {proj}  ") == real
    assert normalize_project_path("") is None
    assert normalize_project_path("   ") is None
    assert normalize_project_path(None) is None
    assert normalize_project_path("/") is None
    assert normalize_project_path(str(Path.home())) is None
    assert normalize_project_path("~") is None


def test_english_voices_interleaved_high_contrast():
    assert len(ENGLISH_VOICES_INTERLEAVED) == 28
    assert not any(v in JA_VOICES or v in ZH_VOICES for v in ENGLISH_VOICES_INTERLEAVED)
    # First 4 voices should span 4 distinct accent/gender prefixes (bf, am, af, bm).
    prefixes = [v[:2] for v in ENGLISH_VOICES_INTERLEAVED[:4]]
    assert len(set(prefixes)) == 4


def test_assign_project_voice_avoids_collisions_and_persists():
    s = {
        **DEFAULTS,
        "voice": "bf_alice",
        "voice_projects": {"/projects/pinned": "am_adam"},
        "auto_project_voices": {},
    }
    v1 = assign_project_voice("/projects/one", s)
    v2 = assign_project_voice("/projects/two", s)
    v3 = assign_project_voice("/projects/three", s)

    assert len({s["voice"], "am_adam", v1, v2, v3}) == 5
    # Calling again for the same project returns the exact same voice.
    assert assign_project_voice("/projects/one", s) == v1
    assert s["auto_project_voices"]["/projects/two"] == v2


def test_assign_project_voice_wraps_deterministically_when_pool_exhausted():
    s = {
        **DEFAULTS,
        "voice": ENGLISH_VOICES_INTERLEAVED[0],
        "voice_projects": {},
        "auto_project_voices": {
            f"/projects/p{i}": v for i, v in enumerate(ENGLISH_VOICES_INTERLEAVED)
        },
    }
    v_a = assign_project_voice("/projects/overflow-project", s)
    assert v_a in ENGLISH_VOICES_INTERLEAVED
    # Deterministic fallback for the same path after clearing its entry.
    del s["auto_project_voices"]["/projects/overflow-project"]
    v_b = assign_project_voice("/projects/overflow-project", s)
    assert v_a == v_b


def test_resolve_voice_precedence(tmp_path):
    proj = tmp_path / "proj_a"
    proj.mkdir()
    real_proj = os.path.realpath(str(proj))

    settings = {
        **DEFAULTS,
        "voice": "af_heart",
        "voice_sources": {"reply": "am_echo"},
        "project_voice_auto": True,
        "voice_projects": {real_proj: "bf_emma"},
        "auto_project_voices": {real_proj: "bm_george"},
    }

    # 1. Explicit voice beats everything
    assert (
        resolve_voice({"voice": "af_nova"}, settings, source="reply", project=str(proj))
        == "af_nova"
    )
    # 2. Manual project pin beats auto, source, and default
    assert resolve_voice({}, settings, source="reply", project=str(proj)) == "bf_emma"
    # 3. Auto project voice beats source and default when no manual pin
    settings["voice_projects"] = {}
    assert resolve_voice({}, settings, source="reply", project=str(proj)) == "bm_george"
    # 4. Disabling project_voice_auto falls through to voice_sources
    settings["project_voice_auto"] = False
    assert resolve_voice({}, settings, source="reply", project=str(proj)) == "am_echo"
    # 5. Manual pin still works even when project_voice_auto is False
    settings["voice_projects"] = {real_proj: "bf_lily"}
    assert resolve_voice({}, settings, source="reply", project=str(proj)) == "bf_lily"


def test_speak_hook_extract_project_and_concurrent_dedup(tmp_path, monkeypatch):
    proj_a = tmp_path / "proj_a"
    proj_b = tmp_path / "proj_b"
    proj_a.mkdir()
    proj_b.mkdir()

    assert speak_hook.extract_project(
        {"workspacePaths": [str(proj_a)]}
    ) == os.path.realpath(str(proj_a))
    assert speak_hook.extract_project(
        {"workspacePaths": [], "cwd": str(proj_b)}
    ) == os.path.realpath(str(proj_b))
    assert speak_hook.extract_project({"cwd": str(Path.home())}) is None

    # End-to-end hook calls from two projects with identical text ("Done.") should both speak.
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        json.dumps(
            {
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "<speak>Done.</speak>",
            }
        )
        + "\n"
    )
    monkeypatch.setattr(speak_hook, "SETTINGS_PATH", str(tmp_path / "missing.json"))
    monkeypatch.setattr(
        speak_hook, "LAST_REPLY_HASH_PATH", str(tmp_path / "last_reply_hash")
    )

    calls = []

    def fake_call(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return {"ok": True}

    with patch("lorikeet.controllers.lorikeet_client.call", side_effect=fake_call):
        for conv_id, proj in (("conv-1", proj_a), ("conv-2", proj_b)):
            payload = {
                "terminationReason": "NO_TOOL_CALL",
                "transcriptPath": str(transcript),
                "conversationId": conv_id,
                "workspacePaths": [str(proj)],
            }
            monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
            speak_hook.main()

    assert len(calls) == 2
    assert calls[0][1]["project"] == os.path.realpath(str(proj_a))
    assert calls[1][1]["project"] == os.path.realpath(str(proj_b))


def test_server_cmd_reply_auto_assigns_and_persists_per_project(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    monkeypatch.setattr(server, "SETTINGS_PATH", settings_path)
    with server.auto_mute_lock:
        server.auto_muted_reasons.clear()
    with server.history_lock:
        server.history.clear()

    enqueued = []

    def fake_enqueue(text, voice, speed, **kwargs):
        enqueued.append((text, voice, speed, kwargs.get("project")))
        server._record_history(
            text, [text], voice, speed, project=kwargs.get("project")
        )
        return 1

    monkeypatch.setattr(server, "enqueue", fake_enqueue)

    proj_a = tmp_path / "alpha"
    proj_b = tmp_path / "beta"
    proj_a.mkdir()
    proj_b.mkdir()

    r1 = server.cmd_reply(
        {"text": "<speak>Hello alpha</speak>", "project": str(proj_a)}
    )
    r2 = server.cmd_reply({"text": "<speak>Hello beta</speak>", "project": str(proj_b)})
    assert r1["voice"] != r2["voice"]
    assert r1["project"] == os.path.realpath(str(proj_a))
    assert r2["project"] == os.path.realpath(str(proj_b))

    # Reloaded settings should have persisted both auto assignments.
    saved = server.load_settings()
    assert saved["auto_project_voices"][os.path.realpath(str(proj_a))] == r1["voice"]
    assert saved["auto_project_voices"][os.path.realpath(str(proj_b))] == r2["voice"]

    # Manual pin overrides auto assignment.
    server.cmd_settings_set({"voice_projects": {str(proj_a): "bm_lewis"}})
    r3 = server.cmd_reply(
        {"text": "<speak>Pinned alpha</speak>", "project": str(proj_a)}
    )
    assert r3["voice"] == "bm_lewis"

    # History exposes project path.
    hist = server.cmd_history({})["items"]
    assert hist[0]["project"] == os.path.realpath(str(proj_a))

    # Clearing auto voices resets auto_project_voices while keeping manual pins.
    server.cmd_settings_set({"clear_auto_project_voices": True})
    saved2 = server.load_settings()
    assert saved2["auto_project_voices"] == {}
    assert saved2["voice_projects"][os.path.realpath(str(proj_a))] == "bm_lewis"


def test_http_get_voices_and_browser_voice_override(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    token_path = tmp_path / "token"
    monkeypatch.setattr(server, "SETTINGS_PATH", settings_path)
    monkeypatch.setattr(server, "TOKEN_PATH", token_path)
    with server.auto_mute_lock:
        server.auto_muted_reasons.clear()

    enqueued = []

    def fake_enqueue(text, voice, speed, **kwargs):
        enqueued.append((text, voice, speed))
        return 1

    monkeypatch.setattr(server, "enqueue", fake_enqueue)

    token = server.load_or_create_token(token_path)
    httpd, thread = server.start_http_server(token, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        # Unauthorized request rejected
        conn.request("GET", "/voices")
        r_unauth = conn.getresponse()
        r_unauth.read()
        assert r_unauth.status == 401

        # Authorized GET /voices returns voice catalog and default_voice
        headers = {"Authorization": f"Bearer {token}"}
        conn.request("GET", "/voices", headers=headers)
        r_ok = conn.getresponse()
        data = json.loads(r_ok.read())
        assert r_ok.status == 200
        assert data["ok"] is True
        assert "American English (female)" in data["voices"]
        assert data["default_voice"] == DEFAULTS["voice"]

        # POST /speak with explicit browser voice overrides default
        body = json.dumps(
            {"text": "Hello from Brave", "source": "extension", "voice": "bf_emma"}
        ).encode()
        conn.request(
            "POST",
            "/speak",
            body=body,
            headers={
                **headers,
                "Content-Type": "application/json",
                "Content-Length": str(len(body)),
            },
        )
        r_speak = conn.getresponse()
        speak_data = json.loads(r_speak.read())
        assert r_speak.status == 200
        assert speak_data["voice"] == "bf_emma"
        assert enqueued[-1][1] == "bf_emma"
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def test_settings_window_project_helpers():
    rows = collect_project_rows(
        voice_projects={"/work/zeta": "bf_emma"},
        auto_project_voices={"/work/alpha": "am_echo", "/work/zeta": "bm_george"},
        project_voice_auto=True,
        default_voice="af_heart",
    )
    assert [r["name"] for r in rows] == ["alpha", "zeta"]
    assert rows[0]["is_pinned"] is False
    assert rows[0]["effective_voice"] == "am_echo"
    assert rows[1]["is_pinned"] is True
    assert rows[1]["effective_voice"] == "bf_emma"

    # When auto is disabled, unpinned projects show default voice as effective.
    rows_off = collect_project_rows(
        voice_projects={"/work/zeta": "bf_emma"},
        auto_project_voices={"/work/alpha": "am_echo"},
        project_voice_auto=False,
        default_voice="af_heart",
    )
    assert rows_off[0]["effective_voice"] == "af_heart"
    assert rows_off[1]["effective_voice"] == "bf_emma"

    home_sub = str(Path.home() / "code" / "lorikeet")
    assert format_project_path(home_sub) == "~/code/lorikeet"
    long_path = "/Volumes/ExternalDrive/very/long/nested/workspace/project_name"
    shortened = format_project_path(long_path, max_len=30)
    assert len(shortened) == 30
    assert "…" in shortened
