"""Text normalization, chunking, filename sanitization, and duration formatting."""

from __future__ import annotations

import re


def normalize_tts_text(text: str) -> str:
    """Normalize common invisible characters, dashes, and whitespace for TTS."""
    text = text.replace("\xad", "")  # soft hyphen
    text = text.replace("\u200b", "")  # zero-width space
    text = text.replace("…", "...")
    text = re.sub(r"\s*[—–]\s*", ", ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def split_into_chunks(text: str, max_len: int = 350) -> list[str]:
    """Split a paragraph into sentence-sized chunks safe for Kokoro's token limit."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks: list[str] = []
    buf = ""

    def flush() -> None:
        nonlocal buf
        if buf:
            chunks.append(buf)
            buf = ""

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(sent) > max_len:
            flush()
            # Break long sentences at commas/semicolons, or whitespace as last resort
            while len(sent) > max_len:
                cut = max(sent.rfind(", ", 0, max_len), sent.rfind("; ", 0, max_len))
                if cut < max_len // 3:
                    cut = sent.rfind(" ", 0, max_len)
                if cut <= 0:
                    cut = max_len
                else:
                    cut += 1
                chunks.append(sent[:cut].strip())
                sent = sent[cut:].strip()
            if sent:
                buf = sent
        elif len(buf) + len(sent) + 1 <= max_len:
            buf = f"{buf} {sent}".strip()
        else:
            flush()
            buf = sent

    flush()
    return chunks


def sanitize_filename(name: str, max_len: int = 80) -> str:
    """Make a string safe for filenames across macOS/Linux/Windows."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" .")
    return cleaned or "Untitled"


def format_duration(seconds: float) -> str:
    mins, secs = divmod(round(seconds), 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}h {mins:02d}m {secs:02d}s"
    return f"{mins}m {secs:02d}s"
