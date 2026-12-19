# Story 04.02: Built-in Toggleable Normalization Rules

## Story
As a technical book listener, I want common patterns like Roman numeral chapters, figure references, version numbers, units/ranges, and commit hashes spoken naturally, with academic citations off by default so code lists aren't broken.

## Scope / Technical Notes
- File: `pronunciations.py`
- Implement independently toggleable built-in rules under `rules:` in YAML:
  - `roman_headings` (default `true`): `Chapter I`, `Part IV`, `Section II`, `Book III`, `Act V`, `Volume II` → Arabic numerals.
  - `references` (default `true`): `Fig. 3.2`, `Tbl. 2`, `Eq. (4)`, `Ch. 7` → expanded words.
  - `version_numbers` (default `true`): `v1.2.3` → `version 1 point 2 point 3`.
  - `units_and_ranges` (default `true`): `10–20ms` → `10 to 20 milliseconds`, `50MB` → `50 megabytes`.
  - `commit_hashes` (default `true`): long hex strings / UUIDs → short cue (`hash`).
  - `citations` (default `false`): `[1, 2]`, `(Smith et al., 2024)`, superscript footnotes → stripped.

## Acceptance Criteria
- [x] Each rule can be toggled on/off independently in YAML.
- [x] `roman_headings` never modifies standalone pronoun `"I"`.
- [x] `citations` is **off** by default so `[1, 2]` stays intact in coding books.
- [x] `2x` is intentionally left untouched.

## Tests
- Parameterized unit tests in `tests/test_pronunciations.py`.
