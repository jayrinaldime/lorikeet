"""Shared custom pronunciation dictionary and built-in TTS normalization rules."""

from __future__ import annotations

import re
from pathlib import Path

from . import loader, writer
from .loader import clear_cache, find_book_pronunciations
from .rules import DEFAULT_RULES, RULE_FUNCS
from .writer import remove_word, set_rule_enabled, set_word_enabled, upsert_word

DEFAULT_DICT_PATH = Path.home() / ".lorikeet" / "pronunciations.yaml"


def ensure_dictionary_file(path: Path | None = None) -> Path:
    """Ensure the pronunciation YAML file exists (with a brief commented template)."""
    return writer.ensure_dictionary_file(
        path if path is not None else DEFAULT_DICT_PATH
    )


def load_dictionary(
    global_path: Path | None = None,
    override_path: Path | None = None,
) -> tuple[dict[str, str], dict[str, bool]]:
    """Load and merge global + optional per-book override YAML."""
    base_path = global_path if global_path is not None else DEFAULT_DICT_PATH
    return loader.load_dictionary(base_path, override_path)


def list_entries(
    path: Path | None = None,
) -> tuple[list[tuple[str, str | None, bool]], dict[str, bool]]:
    """Return all entries (including disabled) and effective rules for a YAML file."""
    target = path if path is not None else DEFAULT_DICT_PATH
    return loader.list_entries(target)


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

    skip_lower = frozenset(w.lower() for w in entries) if entries else frozenset()
    for rule_name, rule_fn in RULE_FUNCS:
        if rules.get(rule_name, DEFAULT_RULES.get(rule_name, False)):
            if rule_name == "code_identifiers":
                text = rule_fn(text, skip_lower=skip_lower)
            else:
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


__all__ = [
    "DEFAULT_DICT_PATH",
    "DEFAULT_RULES",
    "RULE_FUNCS",
    "apply_pronunciations",
    "clear_cache",
    "ensure_dictionary_file",
    "find_book_pronunciations",
    "list_entries",
    "load_dictionary",
    "remove_word",
    "set_rule_enabled",
    "set_word_enabled",
    "upsert_word",
]
