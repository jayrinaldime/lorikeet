"""YAML loading, mtime caching, and per-book merging for pronunciations."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from .rules import DEFAULT_RULES

logger = logging.getLogger("pronunciations")

# Cache: resolved Path -> (mtime_ns, (entries, rules))
# entries maps word -> (say_or_none, enabled_bool)
_cache: dict[
    Path, tuple[int, tuple[dict[str, tuple[str | None, bool]], dict[str, bool]]]
] = {}


def clear_cache() -> None:
    """Clear the in-memory YAML mtime cache (useful for tests)."""
    _cache.clear()


def invalidate_path(path: Path) -> None:
    """Invalidate a single file path from the mtime cache."""
    _cache.pop(path.expanduser().resolve(), None)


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


def load_single_file(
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
    base_path: Path,
    override_path: Path | None = None,
) -> tuple[dict[str, str], dict[str, bool]]:
    """Load and merge global + optional per-book override YAML.

    Returns (enabled_entries, effective_rules).
    """
    merged_entries: dict[str, tuple[str | None, bool]] = {}
    merged_rules = dict(DEFAULT_RULES)

    g_entries, g_rules = load_single_file(base_path)
    merged_entries.update(g_entries)
    merged_rules.update(g_rules)

    if override_path is not None:
        o_entries, o_rules = load_single_file(override_path)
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
    path: Path,
) -> tuple[list[tuple[str, str | None, bool]], dict[str, bool]]:
    """Return all entries (including disabled) and effective rules for a YAML file."""
    raw_entries, raw_rules = load_single_file(path)
    merged_rules = dict(DEFAULT_RULES)
    merged_rules.update(raw_rules)
    entries = [(word, say, enabled) for word, (say, enabled) in raw_entries.items()]
    return entries, merged_rules
