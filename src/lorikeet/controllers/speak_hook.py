#!/usr/bin/env python3
"""Antigravity Stop hook: send the agent's final reply to the local Lorikeet service.
The service decides what to speak (summary / whole reply) from the user's preference."""

import hashlib
import json
import os
import sys

SETTINGS_PATH = os.path.expanduser("~/.lorikeet/settings.json")
LAST_REPLY_HASH_PATH = os.path.expanduser("~/.lorikeet/last_reply_hash")


def is_muted() -> bool:
    try:
        with open(SETTINGS_PATH) as f:
            return bool(json.load(f).get("muted", False))
    except (OSError, ValueError, AttributeError):
        return False


def is_subagent_turn(payload: dict) -> bool:
    """Return True when the hook payload indicates a subagent turn."""
    if payload.get("isSubagent") or payload.get("is_subagent"):
        return True
    if payload.get("agentType") == "subagent" or payload.get("parentConversationId"):
        return True
    transcript = str(payload.get("transcriptPath") or "")
    return "/subagents/" in transcript or "\\subagents\\" in transcript


def reply_hash(text: str, scope: str | None = None) -> str:
    payload = f"{scope}\0{text}" if scope else text
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def extract_project(payload: dict) -> str | None:
    """Return a normalized project root path from the Antigravity hook payload."""
    from ..models.settings import normalize_project_path

    workspaces = payload.get("workspacePaths")
    if isinstance(workspaces, list):
        for entry in workspaces:
            if isinstance(entry, str) and entry.strip():
                norm = normalize_project_path(entry)
                if norm:
                    return norm
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        return normalize_project_path(cwd)
    return None


def load_last_reply_hash() -> str | None:
    try:
        with open(LAST_REPLY_HASH_PATH) as f:
            return f.read().strip() or None
    except OSError:
        return None


def save_last_reply_hash(digest: str) -> None:
    os.makedirs(os.path.dirname(LAST_REPLY_HASH_PATH), exist_ok=True)
    with open(LAST_REPLY_HASH_PATH, "w") as f:
        f.write(digest)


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
            if (
                step.get("step_index") == step_index
                and step.get("type") == "PLANNER_RESPONSE"
            ):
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
    if is_subagent_turn(payload):
        return
    text = last_reply(payload.get("transcriptPath", ""))
    if not text.strip():
        return
    project = extract_project(payload)
    scope = payload.get("conversationId") or project
    digest = reply_hash(text, scope=scope)
    if digest == load_last_reply_hash():
        return
    from .lorikeet_client import call  # imported here so failures stay silent

    extra = {"project": project} if project else {}
    call(
        "reply", text=text, source="reply", timeout=2, **extra
    )  # returns immediately; service speaks async
    save_last_reply_hash(digest)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass  # service down / any error: stay silent, never block the agent
