"""Pure text normalization, chunking, and reply-picking logic."""

from __future__ import annotations

import re

from .pronunciations import apply_pronunciations

SUMMARY_FALLBACK_CHARS = 300
FULL_MAX_CHARS = 6000
HISTORY_PREVIEW_CHARS = 80
SPEAK_TAG = re.compile(r"<speak>(.*?)</speak>", re.S | re.I)

_KANA = r"\u3040-\u309F\u30A0-\u30FF\u31F0-\u31FF\uFF65-\uFF9F"
_HAN = r"\u3005-\u3007\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF"
_CJK_PUNCT = (
    r"\u3000-\u3004\u3008-\u303F\uFF01-\uFF0F\uFF1A-\uFF20\uFF3B-\uFF40\uFF5B-\uFF64"
)
_CJK_CORE = _KANA + _HAN
_KANA_RE = re.compile(f"[{_KANA}]")
_CJK_SPAN_RE = re.compile(
    f"[{_CJK_CORE}](?:[{_CJK_CORE}{_CJK_PUNCT}]|\\s+(?=[{_CJK_CORE}{_CJK_PUNCT}]))*"
)
_CJK_ALL_RE = re.compile(f"[{_CJK_CORE}{_CJK_PUNCT}]+")


def segment_by_script(text: str, han_default: str = "ja") -> list[tuple[str, str]]:
    """Split text into ordered ``(lang, segment)`` runs.

    ``lang`` is one of ``"default"``, ``"ja"``, or ``"zh"``.
    - Runs containing Hiragana or Katakana (and adjacent Han/CJK punctuation)
      classify as ``"ja"``.
    - Han-only runs classify as ``han_default`` (``"ja"`` or ``"zh"``).
    - Pure non-CJK text returns a single ``("default", text)`` segment unchanged.
    """
    if not text:
        return []
    han_lang = han_default if han_default in ("ja", "zh") else "ja"
    matches = list(_CJK_SPAN_RE.finditer(text))
    if not matches:
        return [("default", text)]

    segments: list[tuple[str, str]] = []
    pos = 0
    for match in matches:
        start, end = match.span()
        if start > pos:
            segments.append(("default", text[pos:start]))
        span = match.group(0)
        lang = "ja" if _KANA_RE.search(span) else han_lang
        segments.append((lang, span))
        pos = end
    if pos < len(text):
        segments.append(("default", text[pos:]))

    # Merge adjacent runs with the same language tag.
    merged: list[tuple[str, str]] = []
    for lang, seg in segments:
        if merged and merged[-1][0] == lang:
            merged[-1] = (lang, merged[-1][1] + seg)
        else:
            merged.append((lang, seg))
    return merged


def strip_cjk(text: str) -> str:
    """Remove CJK characters and punctuation, tidying leftover brackets and spacing."""
    if not text:
        return ""
    out = _CJK_ALL_RE.sub(" ", text)
    # Collapse empty brackets/parens created by stripping CJK content.
    prev = None
    while prev != out:
        prev = out
        out = re.sub(r"\(\s*[,;:\s]*\)", " ", out)
        out = re.sub(r"\[\s*[,;:\s]*\]", " ", out)
        out = re.sub(r"\{\s*[,;:\s]*\}", " ", out)
        out = re.sub(r'"\s*"', " ", out)
        out = re.sub(r"'\s*'", " ", out)
    # Tidy spacing and repeated/stray punctuation.
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    out = re.sub(r"([,;:])\s*([,;:])+", r"\1", out)
    out = re.sub(r"([,.;:!?])\s*([.!?])", r"\2", out)
    out = re.sub(r"^\s*[,;:\-–—]+\s*", "", out)
    out = re.sub(r"\s*[,;:\-–—]+\s*$", "", out)
    out = out.strip()
    # If only punctuation/symbols remain, treat as empty.
    if not re.search(r"\w", out):
        return ""
    return out


def clean_text(text: str, apply_rules: bool = True) -> str:
    """Strip markdown so it sounds natural when spoken.

    When ``apply_rules`` is False, pronunciation rewrites are skipped so the
    returned string stays aligned with source text for UI highlighting.
    """
    text = re.sub(r"```.*?```", " code block omitted. ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", "link", text)
    text = re.sub(r"^\s*[#>*\-|]+\s*", "", text, flags=re.M)
    text = re.sub(r"[*_~|]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return apply_pronunciations(text) if apply_rules else text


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
