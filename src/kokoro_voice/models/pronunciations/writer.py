"""Comment-preserving YAML CRUD helpers for the pronunciation dictionary."""

from __future__ import annotations

import re
from pathlib import Path

from .loader import invalidate_path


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


def ensure_dictionary_file(path: Path) -> Path:
    """Ensure the pronunciation YAML file exists (with a brief commented template)."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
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
        invalidate_path(path)
    return path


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
        invalidate_path(path)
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
    invalidate_path(path)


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
                    break
                if len(sub) - len(sub_stripped) == 0:
                    break
                end += 1
            lines[i:end] = new_block
            path.write_text("".join(lines), encoding="utf-8")
            invalidate_path(path)
            return

    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    if lines and lines[-1].strip():
        lines.append("\n")
    lines.extend(new_block)
    path.write_text("".join(lines), encoding="utf-8")
    invalidate_path(path)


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
            invalidate_path(path)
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

        after = stripped[len(target_prefix) :]
        nl = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")

        code_part = after.rstrip("\r\n")
        inline_comment = ""
        if "#" in code_part:
            idx = code_part.index("#")
            if idx == 0 or code_part[idx - 1].isspace():
                inline_comment = code_part[idx:]
                code_part = code_part[:idx]
        value_part = code_part.strip()

        if value_part:
            comment_suffix = f"  {inline_comment}" if inline_comment else ""
            lines[i : i + 1] = [
                f"{word}:{nl}",
                f"  say: {value_part}{comment_suffix}{nl}",
                f"  enabled: {flag}{nl}",
            ]
            path.write_text("".join(lines), encoding="utf-8")
            invalidate_path(path)
            return True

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
        invalidate_path(path)
        return True

    return False
