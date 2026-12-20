import io
import json
import sys
import types

from lorikeet import speak_hook


def _write_jsonl(path, rows):
    with open(path, "w") as f:
        for row in rows:
            if isinstance(row, str):
                f.write(row + "\n")
            else:
                f.write(json.dumps(row) + "\n")


def test_last_reply_picks_final_non_tool_response(tmp_path):
    transcript = tmp_path / "transcript.jsonl"
    _write_jsonl(
        transcript,
        [
            {"source": "USER", "type": "USER_INPUT", "content": "hi"},
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "First draft"},
            "{bad json line",
            {
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "Tool step",
                "tool_calls": [{"name": "x"}],
            },
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Final reply"},
        ],
    )
    assert speak_hook.last_reply(str(transcript)) == "Final reply"


def test_last_reply_falls_back_to_transcript_full_when_truncated(tmp_path):
    compact = tmp_path / "transcript.jsonl"
    full = tmp_path / "transcript_full.jsonl"
    _write_jsonl(
        compact,
        [
            {
                "step_index": 7,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "short...",
                "truncated_fields": ["content"],
            }
        ],
    )
    _write_jsonl(
        full,
        [
            {
                "step_index": 7,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "Full untruncated reply content.",
            }
        ],
    )
    assert speak_hook.last_reply(str(compact)) == "Full untruncated reply content."


def test_main_sends_reply_for_no_tool_call(tmp_path, monkeypatch):
    monkeypatch.setattr(
        speak_hook, "SETTINGS_PATH", str(tmp_path / "missing_settings.json")
    )
    monkeypatch.setattr(speak_hook, "LAST_REPLY_HASH_PATH", str(tmp_path / "last_hash"))
    transcript = tmp_path / "transcript.jsonl"
    _write_jsonl(
        transcript,
        [{"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Done!"}],
    )

    calls = []
    fake_client = types.ModuleType("lorikeet_client")
    fake_client.call = lambda cmd, **kwargs: calls.append((cmd, kwargs))
    monkeypatch.setitem(
        sys.modules, "lorikeet.controllers.lorikeet_client", fake_client
    )
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(transcript)}
            )
        ),
    )

    speak_hook.main()
    assert calls == [("reply", {"text": "Done!", "source": "reply", "timeout": 2})]


def test_main_ignores_other_termination_reasons(tmp_path, monkeypatch):
    monkeypatch.setattr(
        speak_hook, "SETTINGS_PATH", str(tmp_path / "missing_settings.json")
    )
    monkeypatch.setattr(speak_hook, "LAST_REPLY_HASH_PATH", str(tmp_path / "last_hash"))
    transcript = tmp_path / "transcript.jsonl"
    _write_jsonl(
        transcript,
        [{"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Ignored"}],
    )

    calls = []
    fake_client = types.ModuleType("lorikeet_client")
    fake_client.call = lambda cmd, **kwargs: calls.append((cmd, kwargs))
    monkeypatch.setitem(
        sys.modules, "lorikeet.controllers.lorikeet_client", fake_client
    )
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {
                    "terminationReason": "USER_CANCELLED",
                    "transcriptPath": str(transcript),
                }
            )
        ),
    )

    speak_hook.main()
    assert calls == []


def test_is_muted_handles_states_and_invalid_files(tmp_path, monkeypatch):
    settings = tmp_path / "settings.json"
    monkeypatch.setattr(speak_hook, "SETTINGS_PATH", str(settings))

    # Missing file -> False
    assert speak_hook.is_muted() is False

    # Invalid JSON -> False
    settings.write_text("{invalid json")
    assert speak_hook.is_muted() is False

    # muted: false -> False
    settings.write_text(json.dumps({"muted": False}))
    assert speak_hook.is_muted() is False

    # muted: true -> True
    settings.write_text(json.dumps({"muted": True}))
    assert speak_hook.is_muted() is True


def test_main_exits_early_when_muted(tmp_path, monkeypatch):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"muted": True}))
    monkeypatch.setattr(speak_hook, "SETTINGS_PATH", str(settings))

    transcript_calls = []
    monkeypatch.setattr(
        speak_hook, "last_reply", lambda path: transcript_calls.append(path) or "Hi"
    )

    client_calls = []
    fake_client = types.ModuleType("lorikeet_client")
    fake_client.call = lambda cmd, **kwargs: client_calls.append((cmd, kwargs))
    monkeypatch.setitem(
        sys.modules, "lorikeet.controllers.lorikeet_client", fake_client
    )

    transcript = tmp_path / "transcript.jsonl"
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(transcript)}
            )
        ),
    )

    speak_hook.main()
    assert transcript_calls == []
    assert client_calls == []


def test_main_deduplicates_consecutive_replies(tmp_path, monkeypatch):
    monkeypatch.setattr(
        speak_hook, "SETTINGS_PATH", str(tmp_path / "missing_settings.json")
    )
    monkeypatch.setattr(speak_hook, "LAST_REPLY_HASH_PATH", str(tmp_path / "last_hash"))
    transcript = tmp_path / "transcript.jsonl"
    _write_jsonl(
        transcript,
        [{"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Same reply."}],
    )

    calls = []
    fake_client = types.ModuleType("lorikeet_client")
    fake_client.call = lambda cmd, **kwargs: calls.append((cmd, kwargs))
    monkeypatch.setitem(
        sys.modules, "lorikeet.controllers.lorikeet_client", fake_client
    )

    # First trigger sends and stores hash
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(transcript)}
            )
        ),
    )
    speak_hook.main()
    assert len(calls) == 1

    # Second identical trigger is skipped
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(transcript)}
            )
        ),
    )
    speak_hook.main()
    assert len(calls) == 1

    # Distinct reply passes through and updates hash
    _write_jsonl(
        transcript,
        [{"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "New reply."}],
    )
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(transcript)}
            )
        ),
    )
    speak_hook.main()
    assert len(calls) == 2
    assert calls[1] == (
        "reply",
        {"text": "New reply.", "source": "reply", "timeout": 2},
    )


def test_main_skips_subagent_turns(tmp_path, monkeypatch):
    monkeypatch.setattr(
        speak_hook, "SETTINGS_PATH", str(tmp_path / "missing_settings.json")
    )
    monkeypatch.setattr(speak_hook, "LAST_REPLY_HASH_PATH", str(tmp_path / "last_hash"))
    sub_dir = tmp_path / "subagents"
    sub_dir.mkdir()
    transcript = tmp_path / "transcript.jsonl"
    sub_transcript = sub_dir / "transcript.jsonl"
    for p in (transcript, sub_transcript):
        _write_jsonl(
            p,
            [
                {
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "content": "Subagent output.",
                }
            ],
        )

    calls = []
    fake_client = types.ModuleType("lorikeet_client")
    fake_client.call = lambda cmd, **kwargs: calls.append((cmd, kwargs))
    monkeypatch.setitem(
        sys.modules, "lorikeet.controllers.lorikeet_client", fake_client
    )

    payloads = [
        {
            "terminationReason": "NO_TOOL_CALL",
            "isSubagent": True,
            "transcriptPath": str(transcript),
        },
        {
            "terminationReason": "NO_TOOL_CALL",
            "agentType": "subagent",
            "transcriptPath": str(transcript),
        },
        {
            "terminationReason": "NO_TOOL_CALL",
            "parentConversationId": "parent-1",
            "transcriptPath": str(transcript),
        },
        {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(sub_transcript)},
    ]
    for payload in payloads:
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        speak_hook.main()
    assert calls == []


def test_main_does_not_save_hash_if_socket_call_fails(tmp_path, monkeypatch):
    hash_path = tmp_path / "last_hash"
    monkeypatch.setattr(
        speak_hook, "SETTINGS_PATH", str(tmp_path / "missing_settings.json")
    )
    monkeypatch.setattr(speak_hook, "LAST_REPLY_HASH_PATH", str(hash_path))
    transcript = tmp_path / "transcript.jsonl"
    _write_jsonl(
        transcript,
        [{"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Retry me."}],
    )

    def _boom(*args, **kwargs):
        raise ConnectionRefusedError("down")

    fake_client = types.ModuleType("lorikeet_client")
    fake_client.call = _boom
    monkeypatch.setitem(
        sys.modules, "lorikeet.controllers.lorikeet_client", fake_client
    )
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(transcript)}
            )
        ),
    )

    try:
        speak_hook.main()
    except ConnectionRefusedError:
        pass
    assert not hash_path.exists()


def test_main_handles_missing_transcript_silently(tmp_path, monkeypatch):
    monkeypatch.setattr(
        speak_hook, "SETTINGS_PATH", str(tmp_path / "missing_settings.json")
    )
    monkeypatch.setattr(speak_hook, "LAST_REPLY_HASH_PATH", str(tmp_path / "last_hash"))

    calls = []
    fake_client = types.ModuleType("lorikeet_client")
    fake_client.call = lambda cmd, **kwargs: calls.append((cmd, kwargs))
    monkeypatch.setitem(
        sys.modules, "lorikeet.controllers.lorikeet_client", fake_client
    )
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {
                    "terminationReason": "NO_TOOL_CALL",
                    "transcriptPath": str(tmp_path / "does_not_exist.jsonl"),
                }
            )
        ),
    )

    try:
        speak_hook.main()
    except FileNotFoundError:
        pass
    assert calls == []
