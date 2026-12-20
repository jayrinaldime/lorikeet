# Story 18.01: Add CJK Phonemizer Extras and Japanese/Chinese Voices

## Story
As a user, I want Kokoro Voice to know about Japanese and Mandarin Chinese voices and the optional phonemizer packages required to speak them.

## Scope / Technical Notes
- Files: [`pyproject.toml`](../../../pyproject.toml), [`src/kokoro_voice/models/settings.py`](../../../src/kokoro_voice/models/settings.py)
- Declare optional extras (`cjk = ["misaki[ja]", "misaki[zh]"]`) in `pyproject.toml`.
- **Important:** `misaki[ja]` requires an additional one-time dictionary download (`python -m unidic download`, ~526 MB) per Python environment so `unidic/dicdir/mecabrc` exists for `fugashi`/MeCab.
- Add Japanese (`jf_*`, `jm_*`) and Mandarin Chinese (`zf_*`, `zm_*`) voices to `VOICES` in `settings.py` so `ALL_VOICES` and `resolve_voice()` accept them.
- Add `cjk_mode` (`"auto"` | `"skip"`, default `"auto"`) to `DEFAULTS`, plus default fallback voices for Japanese and Chinese (e.g., `ja_voice`, `zh_voice`).

## Acceptance Criteria
- [x] `pyproject.toml` documents/declares the `misaki[ja]` and `misaki[zh]` dependencies cleanly.
- [x] `VOICES` includes Japanese and Mandarin Chinese voice groups matching `hexgrad/Kokoro-82M`.
- [x] `DEFAULTS` includes `cjk_mode` (`"auto"` or `"skip"`), and `load_settings()`/`save_settings()` persist it cleanly.

## Tests
- Unit tests in `tests/` verifying `DEFAULTS`, `ALL_VOICES`, and `cjk_mode` validation/persistence.
