# Story 18.04: Add Menu Bar `cjk_mode` Toggle and Tests

## Story
As a user, I want to toggle between reading Japanese/Chinese aloud (**Auto**) and omitting them (**Skip**) right from the menu bar or CLI without editing JSON files manually.

## Scope / Technical Notes
- Files: [`src/kokoro_voice/views/menubar.py`](../../../src/kokoro_voice/views/menubar.py), [`deploy/kokoro`](../../../deploy/kokoro), `tests/`
- Add a **CJK Text** submenu or toggle in `menubar.py` backed by the `settings` socket command:
  - `Auto (read aloud)` (`cjk_mode: "auto"`)
  - `Skip` (`cjk_mode: "skip"`)
- Group Japanese and Chinese voices cleanly in the menu bar voice submenu (or hide them when `misaki[ja]`/`misaki[zh]` are unavailable, with a subtle note if desired).
- Ensure `deploy/kokoro` supports getting/setting `cjk_mode` alongside existing settings.

## Acceptance Criteria
- [ ] Users can switch between `auto` and `skip` live from the menu bar.
- [ ] Selected `cjk_mode` persists across server restarts via `~/.kokoro-tts/settings.json`.
- [ ] Unit tests cover the new setting handler and menu state wiring.
- [ ] Manual smoke check passes on the `r/AskAChinese` Reddit thread via the Chrome extension in both `auto` and `skip` modes.

## Tests
- `uv run pytest -v` passes all new and existing tests.
