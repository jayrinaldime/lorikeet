# CJK (Chinese & Japanese) Text Handling & Voices

- **Status:** Done
- **Priority:** Medium

## Problem / Goal
When reading mixed-language web pages, Reddit threads (e.g., [this `r/AskAChinese` thread](https://www.reddit.com/r/AskAChinese/comments/1yol15f/is_it_true_that_simu_liu_is_considered_ugly_in/)), or selected text containing Chinese or Japanese characters, the English Kokoro pipeline (`lang_code='a'` / `'b'`) falls back to literally reading out *"Chinese character, Chinese character, Chinese character..."* for every CJK glyph.

Because `Kokoro-82M` only loads American (`a`) and British (`b`) voices in [`src/kokoro_voice/models/settings.py`](../src/kokoro_voice/models/settings.py), and [`get_pipeline()`](../src/kokoro_voice/controllers/server.py) keys pipelines strictly off `voice[0]`, inline CJK spans are neither spoken naturally nor suppressed cleanly.

## Proposal
Yes — **`hexgrad/Kokoro-82M` (`kokoro==0.9.4`) natively supports both Japanese (`lang_code='j'`) and Mandarin Chinese (`lang_code='z'`)** using the same model weights already loaded by the server. Right now, only the extra phonemizer packages (`misaki[ja]`, `misaki[zh]`) are missing from the environment (`fugashi`, `unidic-lite`, `pypinyin`, `jieba` are not installed), and the app only exposes English (`a` / `b`) voices.

Make **native Japanese and Chinese playback** the primary behavior:

1. **Install CJK phonemizer extras**
   - Add `misaki[ja]` and `misaki[zh]` (as optional extras or default dependencies in `pyproject.toml` — see Open Questions).

2. **Add Japanese & Mandarin Chinese voices**
   - Register Japanese (`jf_*`, `jm_*`) and Mandarin Chinese (`zf_*`, `zm_*`) voices in `VOICES` in [`src/kokoro_voice/models/settings.py`](../src/kokoro_voice/models/settings.py) (grouped by language in the menu bar).

3. **Auto-switch pipelines by script in mixed-language text**
   - Segment text into language runs (Latin/English vs. Kana+Kanji/Japanese vs. Han/Chinese).
   - Route each run to the matching `KPipeline` (`a`/`b`, `j`, or `z`) via the existing weight-sharing `get_pipeline()` cache in [`src/kokoro_voice/controllers/server.py`](../src/kokoro_voice/controllers/server.py).

4. **User-selectable "Skip CJK" mode (and automatic fallback)**
   - Add a setting (e.g., `cjk_mode` in `settings.json` with a toggle in the menu bar):
     - **`auto`** (read natively): segment and speak Japanese (`j`) / Chinese (`z`) spans with matching Kokoro voices (default when `misaki[ja]`/`misaki[zh]` are installed).
     - **`skip`** (omit altogether): strip CJK runs (Han/Kanji, Hiragana, Katakana) and tidy up leftover punctuation/whitespace so English-only listeners never hear them at all.
   - Automatically fall back to `skip` (or collapse) if `misaki[ja]` / `misaki[zh]` aren't installed, preventing `espeak-ng` from repeating *"Chinese character"* per glyph.

## Open Questions
- **Default behavior when CJK deps aren't installed:** Silently skip CJK runs, or say a brief placeholder (e.g., *"Chinese text"*, *"Japanese text"*) once per span?
- **Han-only ambiguity:** Unambiguous Kana clearly indicates Japanese (`j`), while Han-only text could be Chinese (`z`) or Japanese Kanji (`j`). Should we use page/source language hints (e.g., `<html lang>` passed from `extension/extract.js`), a user preference, or default Han-only spans to Chinese (`z`)?
- **Packaging impact:** Should `misaki[ja]` / `misaki[zh]` be bundled inside `KokoroVoice.app` or kept opt-in?
- **Scope:** Should Korean (`k` / Hangul) be covered by the same script-detection fallback while we're in there?
