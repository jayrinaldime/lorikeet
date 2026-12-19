# Epic 04: Custom Pronunciation Dictionary

- **Status:** Done
- **Priority:** High
- **Phase:** 1
- **Roadmap:** [`roadmap/done/pronunciation-dictionary.md`](../../../roadmap/done/pronunciation-dictionary.md)
- **Dependencies:** None

## Goal
Fix mispronounced technical words and acronyms (e.g., `kubectl` → `kjˈubɛktᵊl` / *"cube-eck-tul"* → `"cube c t l"`) consistently across **live TTS**, **`epub2audio.py`**, and **`pdf2audio.py`** using a single human-friendly **YAML** dictionary (`~/.kokoro-tts/pronunciations.yaml`) with per-word enable/disable toggles, per-book overrides, and built-in toggleable normalization rules.

## Technical Design
- New shared module `pronunciations.py`:
  - Loads global `~/.kokoro-tts/pronunciations.yaml` (using `PyYAML` — add to `pyproject.toml` if not already present; check deps).
  - Supports both full entry form (`kubectl: {say: cube c t l, enabled: true}`) and shorthand (`kubectl: cube c t l`).
  - Supports optional `rules:` section for built-in toggleable rules:
    - `roman_headings: true` (`Chapter I` → `Chapter 1`, `Part IV` → `Part 4`, without touching pronoun `"I"`)
    - `references: true` (`Fig. 3.2` → `Figure 3.2`, `Eq. (4)` → `Equation 4`, `Ch. 7` → `Chapter 7`)
    - `version_numbers: true` (`v1.2.3` → `version 1 point 2 point 3`)
    - `units_and_ranges: true` (`10–20ms` → `10 to 20 milliseconds`, `50MB` → `50 megabytes`)
    - `commit_hashes: true` (collapse long hex IDs/UUIDs to a short cue)
    - `citations: false` *(off by default to protect code lists `[1, 2]`)*
  - Plain whole-word (`\b...\b`) matching only for user YAML entries in v1.
  - Per-book merge helper: merges sibling `<book-stem>.pronunciations.yaml` or `pronunciations.yaml` next to the source book on top of the global YAML (allowing book-level overrides and `enabled: false`).
  - Live reload via file `mtime` cache for `server.py`.
- Integrate into `clean_text()` in [`server.py`](../../../server.py), and text prep in [`epub2audio.py`](../../../epub2audio.py) and [`pdf2audio.py`](../../../pdf2audio.py).
- Add CLI flags `--no-pronunciations` and `--pronunciations <path>` on `epub2audio.py` and `pdf2audio.py`, plus `kokoro pronounce enable|disable <word>` in [`deploy/kokoro`](../../../deploy/kokoro).

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-yaml-loader-and-per-book-merge.md) | Shared YAML dictionary loader, mtime cache, and per-book merge | `pronunciations.py`, `pyproject.toml` |
| [02](stories/02-builtin-normalization-rules.md) | Implement built-in toggleable rules (Roman headings, refs, versions, units, hashes, citations) | `pronunciations.py` |
| [03](stories/03-integrate-server-epub-pdf.md) | Integrate into `server.py`, `epub2audio.py`, and `pdf2audio.py` | `server.py`, `epub2audio.py`, `pdf2audio.py` |
| [04](stories/04-cli-toggle-and-flags.md) | Add `kokoro pronounce enable/disable` and book CLI flags | `deploy/kokoro`, `epub2audio.py`, `pdf2audio.py` |
| [05](stories/05-pronunciation-unit-tests.md) | Comprehensive unit tests for YAML dict, overrides, and built-in rules | `tests/test_pronunciations.py` |

## Testing Plan
- **Automated (`pytest`):**
  - YAML shorthand + object syntax, `enabled: false` skipped.
  - Whole-word safety: `kubectl` matches `kubectl`, does NOT match `mykubectl`.
  - Per-book override overrides global entry and can disable a global entry for one book.
  - Roman headings: `Chapter IV` → `Chapter 4`, `"I think"` stays `"I think"`.
  - Refs, version numbers, units/ranges, commit hashes transform cleanly.
  - Citations rule is **off** by default (`[1, 2]` untouched), strips when enabled.
  - Live reload detects updated `mtime` in `server.py`.
- **Manual smoke checklist:**
  - `kokoro say "kubectl"` says *"cube c t l"*.
  - Toggle `enabled: false` and run `kokoro say "kubectl"` → reverts without restarting the service.
