# Story 18.03: Route Mixed-Script Runs Across Kokoro Pipelines with Fallback

## Story
As a user, I want Kokoro to automatically switch to its Japanese (`j`) and Chinese (`z`) pipelines when reading mixed-language text in **Auto** mode, skip CJK runs in **Skip** mode, and gracefully fall back if the CJK phonemizer packages aren't installed.

## Scope / Technical Notes
- File: [`src/kokoro_voice/controllers/server.py`](../../../src/kokoro_voice/controllers/server.py)
- Reuse `get_pipeline(voice)` weight sharing (`model=base.model if base else True`) so adding `j` / `z` pipelines does not duplicate `Kokoro-82M` weights in memory.
- Handle `cjk_mode == "skip"` by calling `strip_cjk()` before synthesis; if nothing remains, return cleanly without invoking `afplay`.
- Handle `cjk_mode == "auto"`:
  - Call `segment_by_script(text)` and route each run to the active voice (`"default"`), configured Japanese voice (`"ja"`), or configured Chinese voice (`"zh"`).
  - Concatenate generated audio arrays seamlessly at the pipeline sample rate (24 kHz).
  - If instantiating `KPipeline(lang_code='j'|'z')` raises `ImportError` / missing phonemizer error, log a one-time warning and automatically fall back to skipping that run instead of repeating *"Chinese character"* per glyph.

## Acceptance Criteria
- [x] Mixed English + Chinese/Japanese text invokes the matching language pipelines in order and concatenates audio cleanly.
- [x] `Kokoro-82M` weights are shared across language pipelines via `get_pipeline()`.
- [x] `cjk_mode == "skip"` never calls `j`/`z` pipelines and never passes CJK glyphs to `espeak-ng`.
- [x] Missing `misaki[ja]`/`misaki[zh]` dependencies trigger a clean fallback (no crash, no *"Chinese character"* loop).

## Tests
- Mocked unit/integration tests in `tests/` verifying multi-pipeline dispatch, waveform concatenation, `skip` mode short-circuiting, and missing-dependency fallback.
