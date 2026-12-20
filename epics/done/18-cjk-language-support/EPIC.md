# Epic 18: CJK (Chinese & Japanese) Text Handling & Voices

- **Status:** Done
- **Priority:** Medium
- **Phase:** 2
- **Roadmap:** [`roadmap/done/cjk-language-support.md`](../../../roadmap/done/cjk-language-support.md)
- **Dependencies:** None (reuses existing weight-sharing `get_pipeline()` cache in [`src/kokoro_voice/controllers/server.py`](../../../src/kokoro_voice/controllers/server.py) and `VOICES` in [`src/kokoro_voice/models/settings.py`](../../../src/kokoro_voice/models/settings.py))

## Goal
Handle Chinese and Japanese text cleanly across all speech sources (especially mixed-language web pages and Reddit threads sent via the Chrome extension):
- **Read natively (`cjk_mode: "auto"`):** segment mixed-script text and speak Japanese (`lang_code='j'`) and Mandarin Chinese (`lang_code='z'`) runs with `hexgrad/Kokoro-82M`'s native pipelines.
- **Skip altogether (`cjk_mode: "skip"`):** omit CJK runs cleanly and tidy up leftover punctuation/whitespace — both as a user preference and as an automatic fallback if `misaki[ja]`/`misaki[zh]` are not installed, so English pipelines stop repeating *"Chinese character"* per glyph.

## Technical Design
- **Dependencies (`pyproject.toml`):** add optional extras (`cjk = ["misaki[ja]", "misaki[zh]"]`) — `kokoro==0.9.4` and `misaki==0.9.4` are already installed.
  - **Note (Japanese dictionary):** `misaki[ja]` pulls in `fugashi` + `unidic`, which **does not** bundle the MeCab dictionary (`unidic/dicdir/mecabrc`). Users must run `python -m unidic download` (~526 MB) once per environment (repo `.venv`, `~/.local/share/kokoro-tts/.venv`, or `/Applications/KokoroVoice.app/Contents/Resources/venv`) before Japanese (`j`) synthesis will work; otherwise it triggers the missing-dependency placeholder fallback (`"Japanese text"`).
- **Settings (`src/kokoro_voice/models/settings.py`):**
  - Add `cjk_mode` (`"auto"` | `"skip"`, default `"auto"`) to `DEFAULTS`.
  - Add Japanese (`jf_*`, `jm_*`) and Mandarin Chinese (`zf_*`, `zm_*`) voices to `VOICES` (and optionally per-language default voice keys, e.g., `ja_voice`, `zh_voice`).
- **Script segmentation model (`src/kokoro_voice/models/text_processing.py` or a new small helper module):**
  - Split text into contiguous language runs (`"en"`, `"ja"`, `"zh"`): Kana (Hiragana/Katakana) and Kana+Kanji classify as `"ja"`; Han-only runs classify as `"zh"` (or respect an optional language hint such as `<html lang>` from `extension/extract.js`).
  - Provide a `strip_cjk(text)` helper for `cjk_mode == "skip"` that removes CJK spans and collapses orphaned brackets/punctuation/extra spaces.
- **Synthesis routing (`src/kokoro_voice/controllers/server.py`):**
  - Extend `synthesize()` to honor `cjk_mode`:
    - In `"skip"` mode (or when `misaki[ja]`/`misaki[zh]` fail to import), apply `strip_cjk()` before synthesizing with the active English voice.
    - In `"auto"` mode, iterate over segmented `(lang, chunk)` runs and synthesize each via `get_pipeline(voice_for_lang)`, concatenating waveforms seamlessly while reusing the loaded `Kokoro-82M` weights.
- **Menu bar & CLI (`src/kokoro_voice/views/menubar.py`, `deploy/kokoro`):**
  - Add a **CJK Text** submenu/toggle (`Auto (read aloud)` vs. `Skip`) and group Japanese/Chinese voices cleanly in the voice picker.

## Stories
| Story | Title | Files |
|---|---|---|
| [01](stories/01-deps-and-voices.md) | Add CJK phonemizer extras and Japanese/Chinese voices | `pyproject.toml`, `src/kokoro_voice/models/settings.py` |
| [02](stories/02-script-segmentation-and-skip.md) | Implement script segmentation and CJK skip filter | `src/kokoro_voice/models/` |
| [03](stories/03-pipeline-switching-and-synthesis.md) | Route mixed-script runs across Kokoro pipelines with fallback | `src/kokoro_voice/controllers/server.py` |
| [04](stories/04-menubar-and-tests.md) | Add menu bar `cjk_mode` toggle and unit/integration tests | `src/kokoro_voice/views/menubar.py`, `deploy/kokoro`, `tests/` |

## Testing Plan
- **Automated (`pytest`):** Pure unit tests for script segmentation (English-only, Japanese Kana+Kanji, Mandarin Han, mixed Reddit-style sentences), `strip_cjk()` punctuation cleanup, `cjk_mode` settings validation, and mocked `server.py` synthesis routing (both `auto` with multi-pipeline concatenation and `skip`/missing-dep fallback).
- **Manual macOS smoke check:** Send mixed English + Chinese/Japanese text (including the `r/AskAChinese` Reddit thread via the Chrome extension) through Kokoro in both **Auto** and **Skip** modes.
