"""Pure text normalization, chunking, and reply-picking logic."""

from __future__ import annotations

import re

from .pronunciations import apply_pronunciations

SUMMARY_FALLBACK_CHARS = 300
FULL_MAX_CHARS = 6000
HISTORY_PREVIEW_CHARS = 80
SPEAK_TAG = re.compile(r"<speak>(.*?)</speak>", re.S | re.I)


def clean_text(text: str) -> str:
    """Strip markdown so it sounds natural when spoken."""
    text = re.sub(r"```.*?```", " code block omitted. ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", "link", text)
    text = re.sub(r"^\s*[#>*\-|]+\s*", "", text, flags=re.M)
    text = re.sub(r"[*_~|]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return apply_pronunciations(text)


def split_chunks(text: str, min_len: int = 50, max_len: int = 250) -> list[str]:
    """Split into sentence-sized chunks. Tiny sentences are merged (avoids choppy
    audio); very long ones are broken at commas. The first chunk stays short so
    playback starts quickly."""
    sentences = re.split(r"(?<=[.!?:;])\s+", text)
    pieces = []
    for sent in sentences:
        while len(sent) > max_len:
            cut = sent.rfind(", ", 0, max_len)
            cut = cut + 1 if cut > min_len else max_len
            pieces.append(sent[:cut].strip())
            sent = sent[cut:].strip()
        if sent:
            pieces.append(sent)
    chunks, buf = [], ""
    for piece in pieces:
        buf = f"{buf} {piece}".strip()
        if len(buf) >= min_len:
            chunks.append(buf)
            buf = ""
    if buf:
        if chunks and len(buf) < min_len:
            chunks[-1] += " " + buf
        else:
            chunks.append(buf)
    return chunks


def pick_text(reply: str, mode: str) -> str:
    """summary: the <speak> block, else the opening of the reply.
    full: the whole reply as shown, including the <speak> summary at the end."""
    m = SPEAK_TAG.search(reply)
    if mode == "summary":
        if m and m.group(1).strip():
            return m.group(1).strip()
        text = clean_text(SPEAK_TAG.sub("", reply))
        if len(text) <= SUMMARY_FALLBACK_CHARS:
            return text
        cut = text[:SUMMARY_FALLBACK_CHARS]
        end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        return cut[: end + 1] if end > 80 else cut
    body = SPEAK_TAG.sub("", reply).strip()
    summary = m.group(1).strip() if m else ""
    if len(body) > FULL_MAX_CHARS:  # keep the summary even when the body is cut
        body = body[:FULL_MAX_CHARS]
    return f"{body}\n\n{summary}" if summary else body


def format_preview(text: str, max_chars: int = HISTORY_PREVIEW_CHARS) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= max_chars:
        return flat
    return flat[: max_chars - 1].rstrip() + "…"
