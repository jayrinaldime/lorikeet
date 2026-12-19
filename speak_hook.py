#!/usr/bin/env python3
"""Antigravity Stop hook: send the agent's final reply to the local Kokoro service.
The service decides what to speak (summary / whole reply) from the user's preference."""
import json
import os
import sys

SETTINGS_PATH = os.path.expanduser("~/.kokoro-tts/settings.json")


def is_muted() -> bool:
    try:
        with open(SETTINGS_PATH) as f:
            return bool(json.load(f).get("muted", False))
    except (OSError, ValueError, AttributeError):
        return False


def last_reply_step(path: str):
    found = None
    with open(path) as f:
        for line in f:
            try:
                step = json.loads(line)
            except ValueError:
                continue
            if step.get("source") == "MODEL" and step.get("type") == "PLANNER_RESPONSE":
                if step.get("content") and not step.get("tool_calls"):
                    found = step
    return found


def full_content(path: str, step_index) -> str | None:
    """The compact transcript truncates long fields (~4k chars) and marks them in
    `truncated_fields`; the untruncated step lives in the sibling transcript_full.jsonl."""
    full = os.path.join(os.path.dirname(path), "transcript_full.jsonl")
    if full == path or not os.path.exists(full):
        return None
    with open(full) as f:
        for line in f:
            try:
                step = json.loads(line)
            except ValueError:
                continue
            if step.get("step_index") == step_index and step.get("type") == "PLANNER_RESPONSE":
                return step.get("content")
    return None


def last_reply(path: str) -> str:
    step = last_reply_step(path)
    if not step:
        return ""
    text = step["content"]
    if "content" in (step.get("truncated_fields") or []):
        text = full_content(path, step.get("step_index")) or text
    return text


def main():
    if is_muted():
        return
    payload = json.load(sys.stdin)
    if payload.get("terminationReason") not in (None, "NO_TOOL_CALL"):
        return
    text = last_reply(payload.get("transcriptPath", ""))
    if not text.strip():
        return
    import kokoro_client  # deployed next to this file; imported here so failures stay silent
    kokoro_client.call("reply", text=text, timeout=2)  # returns immediately; service speaks async


try:
    main()
except Exception:
    pass  # service down / any error: stay silent, never block the agent
