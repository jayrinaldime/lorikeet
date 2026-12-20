# Kokoro Voice — Workspace Instructions (`GEMINI.md`)

Follow this checklist whenever implementing an epic from [`epics/`](epics/README.md).

## 1. Read First
- Read the target epic (`epics/<NN-name>/EPIC.md`) and every story in its `stories/` folder before writing code.
- Check dependencies listed in the epic and confirm any open design decisions with the user before coding.

## 2. Implement
- Keep changes minimal and scoped to the epic's stories.
- Reuse existing MVC packages and conventions (`src/kokoro_voice/models/`, `src/kokoro_voice/views/`, `src/kokoro_voice/controllers/`, `deploy/kokoro`; top-level `src/kokoro_voice/*.py` files are thin compatibility shims).
- Put each built-in pronunciation rule in its own file under `src/kokoro_voice/models/pronunciations/rules/`.
- `deploy/install.sh` copies the entire `src/kokoro_voice/` package directory into `~/.local/share/kokoro-tts/kokoro_voice/`.

## 3. Format & Syntax Check (Before Tests)
Always run formatting/lint checks and Python compilation **before** running unit tests:
1. **Formatting / linting:** If `ruff` is installed, run:
   ```bash
   uv run ruff format <changed-py-files>
   uv run ruff check <changed-py-files>
   ```
   Otherwise ensure clean, consistent PEP 8 formatting matching surrounding code.
2. **Compile check (syntax & minor errors):**
   ```bash
   uv run python -m py_compile <changed-py-files>
   ```
   Fix any errors before proceeding.

## 4. Unit & Integration Tests
- Add or update automated tests under `tests/` covering the epic's stories (mock heavy model/`afplay` edges; use short temp dirs under `/tmp` for `AF_UNIX` sockets on macOS because of the 104-byte path limit).
- Run the full test suite:
  ```bash
  uv run pytest -v
  ```
- All tests must pass before marking the epic done.

## 5. Update Epics, Roadmap & `done/` Subfolders
When an epic is complete:
1. **Epics:**
   - Check off completed acceptance criteria (`[x]`) in each story file under `epics/<NN-name>/stories/`.
   - Set `- **Status:** Done` in `epics/<NN-name>/EPIC.md`.
   - **Move the finished epic folder** from `epics/<NN-name>/` into [`epics/done/`](epics/done/README.md) (`epics/done/<NN-name>/`) and update `epics/done/README.md` and `epics/README.md` (adjusting relative links inside the moved files).
2. **Roadmap:**
   - Check off the item (`[x]`) in `roadmap/PRIORITY.md`.
   - Update or remove the active link in `roadmap/README.md`.
   - **Move the finished roadmap file** from `roadmap/<feature>.md` into [`roadmap/done/`](roadmap/done/README.md) (`roadmap/done/<feature>.md`) and update `roadmap/done/README.md`, so that once all features are complete, `roadmap/` contains no unfinished feature files.
   - *(Do not move files out of `docs/` — those remain as reference documentation.)*

## 6. Wrap Up
- Report what changed, the verification commands run (`py_compile` + `pytest`), and any short **manual macOS smoke checks** the user should try (e.g., global hotkeys, menu bar icon, audio playback).
- Do not commit or push to Git unless the user asks (or after they confirm).
