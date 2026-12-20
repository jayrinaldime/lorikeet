"""Shared custom pronunciation dictionary and built-in TTS normalization rules."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

DEFAULT_DICT_PATH = Path.home() / ".kokoro-tts" / "pronunciations.yaml"

DEFAULT_RULES: dict[str, bool] = {
    "roman_headings": True,
    "references": True,
    "version_numbers": True,
    "units_and_ranges": True,
    "commit_hashes": True,
    "citations": False,
}

# Cache: resolved Path -> (mtime_ns, (entries, rules))
# entries maps word -> (say_or_none, enabled_bool)
_cache: dict[
    Path, tuple[int, tuple[dict[str, tuple[str | None, bool]], dict[str, bool]]]
] = {}


def clear_cache() -> None:
    """Clear the in-memory YAML mtime cache (useful for tests)."""
    _cache.clear()


# ---------- Roman numerals ----------

_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_ROMAN_HEADING_RE = re.compile(
    r"\b(Chapter|Part|Section|Book|Act|Volume)\s+(M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))\b",
    re.IGNORECASE,
)


def _roman_to_int(s: str) -> int:
    total = 0
    prev = 0
    for ch in reversed(s):
        val = _ROMAN_VALUES[ch]
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total


def _apply_roman_headings(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        keyword, roman = match.group(1), match.group(2)
        if not roman or not roman.isupper():
            return match.group(0)
        return f"{keyword} {_roman_to_int(roman)}"

    return _ROMAN_HEADING_RE.sub(repl, text)


# ---------- References ----------

_REF_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bFigs?\.\s*(?=\d|\()", re.IGNORECASE), "Figure "),
    (re.compile(r"\b(?:Tbl|Tab)\.\s*(?=\d|\()", re.IGNORECASE), "Table "),
    (re.compile(r"\bEq\.\s*\((\d+(?:\.\d+)*)\)", re.IGNORECASE), r"Equation \1"),
    (re.compile(r"\bEq\.\s*(?=\d)", re.IGNORECASE), "Equation "),
    (
        re.compile(r"\b(?:Ch|Chap)\.\s*(?=\d|[IVXLCDM]+\b)", re.IGNORECASE),
        "Chapter ",
    ),
    (re.compile(r"\bSec\.\s*(?=\d|[IVXLCDM]+\b)", re.IGNORECASE), "Section "),
]


def _apply_references(text: str) -> str:
    for pattern, repl in _REF_PATTERNS:
        text = pattern.sub(repl, text)
    return text


# ---------- Version numbers ----------

_VERSION_RE = re.compile(r"\bv(\d+(?:\.\d+)+)\b")


def _apply_version_numbers(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        spoken = " point ".join(match.group(1).split("."))
        return f"version {spoken}"

    return _VERSION_RE.sub(repl, text)


# ---------- Units & ranges ----------

_UNIT_NAMES: dict[str, str] = {
    "ns": "nanoseconds",
    "us": "microseconds",
    "µs": "microseconds",
    "μs": "microseconds",
    "ms": "milliseconds",
    "kB": "kilobytes",
    "KB": "kilobytes",
    "MB": "megabytes",
    "GB": "gigabytes",
    "TB": "terabytes",
    "PB": "petabytes",
    "Hz": "hertz",
    "kHz": "kilohertz",
    "MHz": "megahertz",
    "GHz": "gigahertz",
    "kbps": "kilobits per second",
    "Mbps": "megabits per second",
    "Gbps": "gigabits per second",
    "KB/s": "kilobytes per second",
    "MB/s": "megabytes per second",
    "GB/s": "gigabytes per second",
    "px": "pixels",
}

_UNIT_ALT = "|".join(re.escape(u) for u in sorted(_UNIT_NAMES, key=len, reverse=True))
_UNIT_RANGE_RE = re.compile(
    rf"\b(\d+(?:\.\d+)?)\s*[–—-]\s*(\d+(?:\.\d+)?)\s*({_UNIT_ALT})\b"
)
_UNIT_SINGLE_RE = re.compile(rf"\b(\d+(?:\.\d+)?)\s*({_UNIT_ALT})\b")


def _apply_units_and_ranges(text: str) -> str:
    text = _UNIT_RANGE_RE.sub(
        lambda m: f"{m.group(1)} to {m.group(2)} {_UNIT_NAMES[m.group(3)]}",
        text,
    )
    text = _UNIT_SINGLE_RE.sub(
        lambda m: f"{m.group(1)} {_UNIT_NAMES[m.group(2)]}",
        text,
    )
    return text


# ---------- Commit hashes / UUIDs / long hex IDs ----------

_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_HEX_PREFIX_RE = re.compile(r"\b0x[0-9a-fA-F]{12,}\b")
_LONG_HEX_RE = re.compile(
    r"\b(?=[0-9a-fA-F]*[a-fA-F])(?=[0-9a-fA-F]*\d)[0-9a-fA-F]{12,}\b"
)


def _apply_commit_hashes(text: str) -> str:
    text = _UUID_RE.sub("hash", text)
    text = _HEX_PREFIX_RE.sub("hash", text)
    text = _LONG_HEX_RE.sub("hash", text)
    return text


# ---------- Citations & footnotes (off by default) ----------

_NUMERIC_CITATION_RE = re.compile(r"\s*\[\d+(?:\s*[-–,]\s*\d+)*\]")
_AUTHOR_YEAR_CITATION_RE = re.compile(
    r"\s*\([A-Z][A-Za-z-]+(?:\s+et\s+al\.)?(?:\s*(?:&|and)\s*[A-Z][A-Za-z-]+)?,\s*\d{4}[a-z]?(?:;\s*[^)]+)?\)"
)
_SUPERSCRIPT_FOOTNOTE_RE = re.compile(r"[¹²³⁴⁵⁶⁷⁸⁹⁰]+")


def _apply_citations(text: str) -> str:
    text = _NUMERIC_CITATION_RE.sub("", text)
    text = _AUTHOR_YEAR_CITATION_RE.sub("", text)
    text = _SUPERSCRIPT_FOOTNOTE_RE.sub("", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    text = re.sub(r" {2,}", " ", text)
    return text


_RULE_FUNCS = [
    ("citations", _apply_citations),
    ("commit_hashes", _apply_commit_hashes),
    ("references", _apply_references),
    ("roman_headings", _apply_roman_headings),
    ("version_numbers", _apply_version_numbers),
    ("units_and_ranges", _apply_units_and_ranges),
]


# ---------- YAML loading & merging ----------


def _parse_yaml_data(
    raw: Any, path: Path
) -> tuple[dict[str, tuple[str | None, bool]], dict[str, bool]]:
    if raw is None:
        return {}, {}
    if not isinstance(raw, dict):
        logger.warning("Ignoring %s: top-level YAML must be a mapping", path)
        return {}, {}

    entries: dict[str, tuple[str | None, bool]] = {}
    rules: dict[str, bool] = {}

    for key, value in raw.items():
        if key == "rules":
            if isinstance(value, dict):
                for rname, rval in value.items():
                    if isinstance(rval, bool):
                        rules[str(rname)] = rval
                    else:
                        logger.warning(
                            "Ignoring non-boolean rule %r in %s", rname, path
                        )
            else:
                logger.warning("Ignoring 'rules' in %s: expected a mapping", path)
            continue

        word = str(key)
        if not word:
            continue

        if isinstance(value, str):
            entries[word] = (value, True)
        elif isinstance(value, dict):
            enabled = value.get("enabled", True)
            if not isinstance(enabled, bool):
                logger.warning("Ignoring invalid 'enabled' for %r in %s", word, path)
                continue
            say = value.get("say")
            if say is not None and not isinstance(say, str):
                logger.warning("Ignoring invalid 'say' for %r in %s", word, path)
                continue
            entries[word] = (say, enabled)
        else:
            logger.warning("Ignoring invalid entry %r in %s", word, path)

    return entries, rules


def _load_single_file(
    path: Path,
) -> tuple[dict[str, tuple[str | None, bool]], dict[str, bool]]:
    resolved = path.expanduser().resolve()
    try:
        mtime_ns = resolved.stat().st_mtime_ns
    except FileNotFoundError:
        _cache.pop(resolved, None)
        return {}, {}

    cached = _cache.get(resolved)
    if cached is not None and cached[0] == mtime_ns:
        return cached[1]

    try:
        text = resolved.read_text(encoding="utf-8")
        raw = yaml.safe_load(text)
    except (OSError, yaml.YAMLError) as exc:
        logger.warning("Failed to parse pronunciation dictionary %s: %s", resolved, exc)
        if cached is not None:
            return cached[1]
        return {}, {}

    parsed = _parse_yaml_data(raw, resolved)
    _cache[resolved] = (mtime_ns, parsed)
    return parsed


def find_book_pronunciations(book_path: Path) -> Path | None:
    """Return sibling per-book override YAML next to book_path, if present."""
    stem_candidate = book_path.with_name(f"{book_path.stem}.pronunciations.yaml")
    if stem_candidate.is_file():
        return stem_candidate
    dir_candidate = book_path.parent / "pronunciations.yaml"
    if dir_candidate.is_file():
        return dir_candidate
    return None


def load_dictionary(
    global_path: Path | None = None,
    override_path: Path | None = None,
) -> tuple[dict[str, str], dict[str, bool]]:
    """Load and merge global + optional per-book override YAML.

    Returns (enabled_entries, effective_rules).
    """
    base_path = global_path if global_path is not None else DEFAULT_DICT_PATH
    merged_entries: dict[str, tuple[str | None, bool]] = {}
    merged_rules = dict(DEFAULT_RULES)

    g_entries, g_rules = _load_single_file(base_path)
    merged_entries.update(g_entries)
    merged_rules.update(g_rules)

    if override_path is not None:
        o_entries, o_rules = _load_single_file(override_path)
        for word, (say, enabled) in o_entries.items():
            if say is None and word in merged_entries:
                merged_entries[word] = (merged_entries[word][0], enabled)
            else:
                merged_entries[word] = (say, enabled)
        merged_rules.update(o_rules)

    enabled_entries = {
        word: say
        for word, (say, enabled) in merged_entries.items()
        if enabled and say is not None
    }
    return enabled_entries, merged_rules


def list_entries(
    path: Path | None = None,
) -> tuple[list[tuple[str, str | None, bool]], dict[str, bool]]:
    """Return all entries (including disabled) and effective rules for a YAML file."""
    target = path if path is not None else DEFAULT_DICT_PATH
    raw_entries, raw_rules = _load_single_file(target)
    merged_rules = dict(DEFAULT_RULES)
    merged_rules.update(raw_rules)
    entries = [(word, say, enabled) for word, (say, enabled) in raw_entries.items()]
    return entries, merged_rules


def apply_pronunciations(
    text: str,
    global_path: Path | None = None,
    override_path: Path | None = None,
    *,
    entries: dict[str, str] | None = None,
    rules: dict[str, bool] | None = None,
) -> str:
    """Apply enabled YAML dictionary entries and built-in normalization rules."""
    if not text:
        return text

    if entries is None or rules is None:
        loaded_entries, loaded_rules = load_dictionary(global_path, override_path)
        if entries is None:
            entries = loaded_entries
        if rules is None:
            rules = loaded_rules

    for rule_name, rule_fn in _RULE_FUNCS:
        if rules.get(rule_name, DEFAULT_RULES.get(rule_name, False)):
            text = rule_fn(text)

    if entries:
        lower_entries = {w.lower(): say for w, say in entries.items()}
        pattern = re.compile(
            r"\b("
            + "|".join(re.escape(w) for w in sorted(entries, key=len, reverse=True))
            + r")\b",
            re.IGNORECASE,
        )
        text = pattern.sub(lambda m: lower_entries[m.group(0).lower()], text)

    return text


# ---------- CLI toggle helper (preserves comments) ----------


def _invalidate_path(path: Path) -> None:
    _cache.pop(path.expanduser().resolve(), None)


def _format_yaml_scalar(value: str) -> str:
    """Quote a YAML scalar if it contains characters that could break parsing."""
    if not value:
        return '""'
    needs_quotes = (
        value[0]
        in ("'", '"', "[", "{", "!", "&", "*", "?", "|", ">", "%", "@", "`", "-", ":")
        or value != value.strip()
        or any(ch in value for ch in (": ", " #", "\n", "\r"))
        or value.lower() in ("true", "false", "null", "yes", "no", "on", "off")
    )
    if needs_quotes:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def ensure_dictionary_file(path: Path | None = None) -> Path:
    """Ensure the pronunciation YAML file exists (with a brief commented template)."""
    target = path if path is not None else DEFAULT_DICT_PATH
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            "# Custom pronunciation dictionary for Kokoro Voice\n"
            "# Changes take effect immediately.\n"
            "#\n"
            "# Examples:\n"
            "# kubectl: cube c t l\n"
            "# nginx:\n"
            "#   say: engine x\n"
            "#   enabled: true\n",
            encoding="utf-8",
        )
        _invalidate_path(target)
    return target


def set_rule_enabled(path: Path, rule: str, enabled: bool) -> None:
    """Toggle a built-in normalization rule under `rules:` while preserving comments."""
    ensure_dictionary_file(path)
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    flag = "true" if enabled else "false"

    rules_idx: int | None = None
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if indent == 0 and stripped.startswith("rules:"):
            rules_idx = i
            break

    if rules_idx is None:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        if lines and lines[-1].strip():
            lines.append("\n")
        lines.append("rules:\n")
        lines.append(f"  {rule}: {flag}\n")
        path.write_text("".join(lines), encoding="utf-8")
        _invalidate_path(path)
        return

    rule_line_idx: int | None = None
    insert_idx = rules_idx + 1
    j = rules_idx + 1
    while j < len(lines):
        sub = lines[j]
        sub_stripped = sub.lstrip()
        if not sub_stripped or sub_stripped.startswith("#"):
            j += 1
            continue
        sub_indent = len(sub) - len(sub_stripped)
        if sub_indent == 0:
            break
        insert_idx = j + 1
        if re.match(rf"^{re.escape(rule)}\s*:", sub_stripped):
            rule_line_idx = j
            break
        j += 1

    if rule_line_idx is not None:
        sub = lines[rule_line_idx]
        sub_nl = "\r\n" if sub.endswith("\r\n") else "\n"
        sub_indent_str = sub[: len(sub) - len(sub.lstrip())]
        sub_comment = ""
        sub_code = sub.rstrip("\r\n")
        if "#" in sub_code:
            cidx = sub_code.index("#")
            if cidx > 0 and sub_code[cidx - 1].isspace():
                sub_comment = "  " + sub_code[cidx:]
        lines[rule_line_idx] = f"{sub_indent_str}{rule}: {flag}{sub_comment}{sub_nl}"
    else:
        lines.insert(insert_idx, f"  {rule}: {flag}\n")

    path.write_text("".join(lines), encoding="utf-8")
    _invalidate_path(path)


def upsert_word(path: Path, word: str, say: str, enabled: bool = True) -> None:
    """Add or update a top-level word entry in YAML while preserving comments."""
    word = word.strip()
    say = say.strip()
    if not word or not say:
        raise ValueError("Both word and replacement must be non-empty")

    ensure_dictionary_file(path)
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    flag = "true" if enabled else "false"
    formatted_key = _format_yaml_scalar(word)
    formatted_say = _format_yaml_scalar(say)
    new_block = [
        f"{formatted_key}:\n",
        f"  say: {formatted_say}\n",
        f"  enabled: {flag}\n",
    ]

    in_rules = False
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if indent == 0 and stripped and not stripped.startswith("#"):
            in_rules = stripped.startswith("rules:")
        if in_rules or indent != 0:
            continue
        if stripped.startswith((f"{word}:", f"{formatted_key}:")):
            end = i + 1
            while end < len(lines):
                sub = lines[end]
                sub_stripped = sub.lstrip()
                if not sub_stripped or sub_stripped.startswith("#"):
                    # Keep blank/comment lines belonging to subsequent entries
                    break
                if len(sub) - len(sub_stripped) == 0:
                    break
                end += 1
            lines[i:end] = new_block
            path.write_text("".join(lines), encoding="utf-8")
            _invalidate_path(path)
            return

    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    if lines and lines[-1].strip():
        lines.append("\n")
    lines.extend(new_block)
    path.write_text("".join(lines), encoding="utf-8")
    _invalidate_path(path)


def remove_word(path: Path, word: str) -> bool:
    """Remove a top-level word entry from YAML while preserving comments.

    Returns True if the entry was found and removed, False otherwise.
    """
    if not path.is_file():
        return False

    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    formatted_key = _format_yaml_scalar(word)
    in_rules = False

    for i, line in enumerate(lines):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if indent == 0 and stripped and not stripped.startswith("#"):
            in_rules = stripped.startswith("rules:")
        if in_rules or indent != 0:
            continue
        if stripped.startswith((f"{word}:", f"{formatted_key}:")):
            end = i + 1
            while end < len(lines):
                sub = lines[end]
                sub_stripped = sub.lstrip()
                if not sub_stripped or sub_stripped.startswith("#"):
                    break
                if len(sub) - len(sub_stripped) == 0:
                    break
                end += 1
            del lines[i:end]
            path.write_text("".join(lines), encoding="utf-8")
            _invalidate_path(path)
            return True

    return False


def set_word_enabled(path: Path, word: str, enabled: bool) -> bool:
    """Toggle enabled: true|false for `word` in YAML while preserving comments.

    Returns True if the entry was found and updated, False otherwise.
    """
    if not path.is_file():
        return False

    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    flag = "true" if enabled else "false"
    target_prefix = f"{word}:"
    in_rules = False

    for i, line in enumerate(lines):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)

        if indent == 0 and stripped and not stripped.startswith("#"):
            in_rules = stripped.startswith("rules:")
        if in_rules or indent != 0 or not stripped.startswith(target_prefix):
            continue

        # Found top-level `<word>:` line
        after = stripped[len(target_prefix) :]
        # Strip trailing newline for manipulation
        nl = "\n" if line.endswith("\n") else ""
        if line.endswith("\r\n"):
            nl = "\r\n"

        # Check for inline comment
        code_part = after.rstrip("\r\n")
        inline_comment = ""
        if "#" in code_part:
            idx = code_part.index("#")
            # Only treat as comment if preceded by whitespace or at start
            if idx == 0 or code_part[idx - 1].isspace():
                inline_comment = code_part[idx:]
                code_part = code_part[:idx]
        value_part = code_part.strip()

        if value_part:
            # Shorthand: `word: replacement` -> expand to object syntax
            comment_suffix = f"  {inline_comment}" if inline_comment else ""
            lines[i : i + 1] = [
                f"{word}:{nl}",
                f"  say: {value_part}{comment_suffix}{nl}",
                f"  enabled: {flag}{nl}",
            ]
            path.write_text("".join(lines), encoding="utf-8")
            _invalidate_path(path)
            return True

        # Mapping block: scan indented lines under this key
        j = i + 1
        enabled_idx: int | None = None
        while j < len(lines):
            sub = lines[j]
            sub_stripped = sub.lstrip()
            if not sub_stripped or sub_stripped.startswith("#"):
                j += 1
                continue
            sub_indent = len(sub) - len(sub_stripped)
            if sub_indent == 0:
                break
            if re.match(r"^enabled\s*:", sub_stripped):
                enabled_idx = j
                break
            j += 1

        if enabled_idx is not None:
            sub = lines[enabled_idx]
            sub_nl = (
                "\r\n" if sub.endswith("\r\n") else ("\n" if sub.endswith("\n") else "")
            )
            sub_indent_str = sub[: len(sub) - len(sub.lstrip())]
            sub_comment = ""
            sub_code = sub.rstrip("\r\n")
            if "#" in sub_code:
                cidx = sub_code.index("#")
                if cidx > 0 and sub_code[cidx - 1].isspace():
                    sub_comment = "  " + sub_code[cidx:]
            lines[enabled_idx] = f"{sub_indent_str}enabled: {flag}{sub_comment}{sub_nl}"
        else:
            lines.insert(i + 1, f"  enabled: {flag}{nl}")

        path.write_text("".join(lines), encoding="utf-8")
        _invalidate_path(path)
        return True

    return False
