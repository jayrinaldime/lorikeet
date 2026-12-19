import io
import json
import sys
import types

import speak_hook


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
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Tool step", "tool_calls": [{"name": "x"}]},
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
    transcript = tmp_path / "transcript.jsonl"
    _write_jsonl(
        transcript,
        [{"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Done!"}],
    )

    calls = []
    fake_client = types.ModuleType("kokoro_client")
    fake_client.call = lambda cmd, **kwargs: calls.append((cmd, kwargs))
    monkeypatch.setitem(sys.modules, "kokoro_client", fake_client)
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(transcript)})),
    )

    speak_hook.main()
    assert calls == [("reply", {"text": "Done!", "timeout": 2})]


def test_main_ignores_other_termination_reasons(tmp_path, monkeypatch):
    transcript = tmp_path / "transcript.jsonl"
    _write_jsonl(
        transcript,
        [{"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Ignored"}],
    )

    calls = []
    fake_client = types.ModuleType("kokoro_client")
    fake_client.call = lambda cmd, **kwargs: calls.append((cmd, kwargs))
    monkeypatch.setitem(sys.modules, "kokoro_client", fake_client)
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"terminationReason": "USER_CANCELLED", "transcriptPath": str(transcript)})),
    )

    speak_hook.main()
    assert calls == []
