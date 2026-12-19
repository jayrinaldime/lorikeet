# Custom Pronunciation Dictionary

- **Status:** Done
- **Priority:** High

## Problem / Goal
TTS often mispronounces technical acronyms, package names, and domain terms (e.g., `kubectl` is pronounced `kjˈubɛktᵊl` / *"cube-eck-tul"* instead of *"kube control"* or *"kube C-T-L"*). Fixing them manually in prompts isn't practical.

## Proposal
- Store a single shared user-editable **YAML** file at `~/.kokoro-tts/pronunciations.yaml` (easier to edit by hand, supports comments, no trailing-comma errors).
- Support per-entry enable/disable so words can be toggled on and off without deleting them:
  ```yaml
  kubectl:
    say: cube c t l
    enabled: true

  Kokoro:
    say: ko-ko-ro
    enabled: false

  # Shorthand (treated as enabled: true)
  # kubectl: kube control
  ```
- Put loading and replacement logic in a small shared helper module so it is applied consistently across:
  - [`server.py`](../../server.py) (live TTS inside `clean_text()`, with live reload on file mtime)
  - [`epub2audio.py`](../../epub2audio.py) (EPUB → audiobook conversion)
  - [`pdf2audio.py`](../../pdf2audio.py) (PDF → audiobook conversion)
- Provide CLI commands (e.g., `kokoro pronounce enable|disable <word>`) or an easy edit shortcut so toggling words is fast.
- **Matching:** Plain whole-word (word-boundary) matching only for v1—simple and predictable. Opt-in regex rules in YAML can be added later if a concrete use case comes up.
- **Built-in toggleable rules** (applied alongside the YAML dictionary, each independently enable/disableable):
  - **Roman numeral headings:** Convert Roman numerals in structural headings (e.g., `Chapter I`, `Part IV`, `Section II`, `Book III`, `Act V`, `Volume II`) to Arabic numbers (`Chapter 1`, `Part 4`, etc.) so *"Chapter I"* isn't read as *"Chapter eye"* without affecting the pronoun *"I"*.
  - **Figure / Table / Equation / Chapter refs:** Expand abbreviations like `Fig. 3.2` → *"Figure 3.2"*, `Eq. (4)` → *"Equation 4"*, `Ch. 7` → *"Chapter 7"*.
  - **Version numbers:** Read versions naturally, e.g. `v1.2.3` → *"version 1 point 2 point 3"*.
  - **Units & ranges:** Expand ranges and common units, e.g. `10–20ms` → *"10 to 20 milliseconds"*, `50MB` → *"50 megabytes"*.
  - **Commit hashes / UUIDs / long hex IDs:** Collapse long hex strings (e.g., `a3f91c2e7b4d...`) into a short cue (e.g., *"hash"* or the first few characters) instead of spelling out every character.
  - **Citations & footnotes** *(off by default)*: Strip inline academic citations like `[1, 2]`, `(Smith et al., 2024)`, or trailing superscript footnote numbers. Disabled by default so it won't accidentally strip code list literals (e.g., `[1, 2]`) in technical/coding books; opt in globally or per book via the YAML override.
- **Per-book override:** In [`epub2audio.py`](../../epub2audio.py) and [`pdf2audio.py`](../../pdf2audio.py), automatically check for a sibling YAML override file next to the source book (e.g., `<book-stem>.pronunciations.yaml` or `pronunciations.yaml` in the same folder) and merge it on top of the global `~/.kokoro-tts/pronunciations.yaml` (so book-specific entries override global ones, including setting `enabled: false` for a single book).
- Optional CLI flag on `epub2audio.py` / `pdf2audio.py` (e.g., `--no-pronunciations` or `--pronunciations <path>`) to bypass or swap the dictionary for a specific book.

## Open Questions
_None — ready to implement._
