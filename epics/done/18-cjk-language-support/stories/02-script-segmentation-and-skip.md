# Story 18.02: Implement Script Segmentation and CJK Skip Filter

## Story
As a user reading mixed-language pages (like Reddit threads), I want text cleanly split into English, Japanese, and Chinese runs — and cleanly stripped when **Skip** mode is enabled — without mangled punctuation or leftover silence markers.

## Scope / Technical Notes
- Files: [`src/kokoro_voice/models/text_processing.py`](../../../src/kokoro_voice/models/text_processing.py) (or a small dedicated helper module under `src/kokoro_voice/models/`).
- Implement `segment_by_script(text, han_default="zh")` returning `list[tuple[str, str]]` of `(lang, segment)` where `lang` is `"default"`, `"ja"`, or `"zh"`.
  - Runs containing Hiragana/Katakana (and adjacent Kanji/CJK punctuation) classify as `"ja"`.
  - Han-only runs classify as `han_default` (`"zh"` by default; can accept a hint from page `<html lang>` later).
  - Preserve punctuation and spacing naturally so English sentences aren't needlessly fragmented.
- Implement `strip_cjk(text)` for `cjk_mode == "skip"`:
  - Remove Han, Hiragana, Katakana, and orphaned CJK punctuation.
  - Tidy up empty parentheses (e.g. `()`), repeated spaces, and stray leading/trailing punctuation.

## Acceptance Criteria
- [x] Pure English text returns a single `"default"` segment unchanged.
- [x] Mixed English + Chinese and English + Japanese sentences split accurately into ordered segments.
- [x] `strip_cjk()` removes all CJK glyphs and leaves clean, readable English punctuation and spacing.
- [x] CJK-only input in `skip` mode returns an empty string (skipped silently without error).

## Tests
- Parameterized unit tests in `tests/` covering English-only, Chinese-only, Japanese Kana+Kanji, mixed Reddit-style sentences, and empty-parens/punctuation cleanup.
