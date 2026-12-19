# Tests & Hardening

- **Status:** Planned
- **Priority:** Medium (core `pytest` setup recommended alongside Phase 1)

Testing strategy and hardening items carried over from [`docs/PLAN.md`](../docs/PLAN.md).

## Testing Strategy (3 Layers)

Most of Kokoro Voice can be tested automatically with `pytest` **without loading the Kokoro-82M model or playing audio out loud**.

### 1. Fast Unit Tests (< 1 s, no model, no audio)
Directly test pure functions using `tmp_path` and fake inputs:
- **`server.py`:** `clean_text`, `split_chunks`, `pick_text` (summary vs. whole reply), `_speed`, `load_settings` / `save_settings`, and `dispatch` command routing/error handling.
- **`speak_hook.py`:** `last_reply_step`, `last_reply`, truncation fallback to `transcript_full.jsonl`, skipping tool-call turns, and early exit when `muted: true`.
- **Pronunciation dictionary (when built):** YAML loading, per-word `enabled: true/false`, per-book override merging, whole-word boundaries (`kubectl` doesn't match `mykubectl`), Roman numeral headings (doesn't touch pronoun `"I"`), Figure/Table/Eq refs, version numbers, units/ranges, commit hashes/UUIDs, and opt-in citations off by default.

### 2. Mocked Engine & Socket Integration Tests (~1–2 s)
Mock only the two heavy boundaries:
- Stub the Kokoro pipeline to record text and write a tiny dummy `.wav` file.
- Stub `subprocess.Popen([afplay, ...])` with a fake process object.

Automated checks:
- FIFO queue ordering and ready-audio buffer cap (≤ 5).
- `stop` clears pending chunks, ready audio, and terminates current playback.
- Setting `muted: true` immediately triggers `clear_all()` and rejects new requests.
- `pause` / `resume` and rewind history (once implemented).
- Real client–server round trips over a temporary Unix socket (`tmp_path/kokoro.sock`) via `kokoro_client.py`.

### 3. Short Manual Smoke Checklists (macOS OS / UI bits only)
Only items that require real macOS interaction stay manual, listed as short checklists inside each epic's design doc:
- Pressing global hotkeys from another focused app.
- Highlighting text + clipboard restore (and macOS Accessibility permission UX).
- Menu bar icon state updating immediately.
- Listening to actual audio / pronunciation quality (e.g., `kokoro say "kubectl"`).

## Proposed Layout
```text
tests/
├── test_server_units.py       # clean_text, split_chunks, pick_text, settings, dispatch
├── test_engine_and_socket.py  # mocked Kokoro + afplay, temp Unix socket round trips
├── test_speak_hook.py         # transcript parsing, truncation fallback, mute early-exit
└── test_pronunciations.py     # YAML dict, toggles, per-book overrides, built-in rules
```

Run with:
```bash
uv run pytest
```

## Reliability & Hardening
- **Reboot test:** Confirm the `launchd` service and menu bar icon come back automatically after restart.
- **24 h soak test:** Confirm stable memory usage, no leaked temp audio files, and reliable playback over a full day.
- **Optional explorations:** In-process playback (`sounddevice`) instead of `afplay`; unloading the model when idle to free memory.

## Workflow Note
Every epic design doc should include:
1. Automated `pytest` test cases covering its core logic.
2. A short manual smoke checklist for any macOS UI/OS behavior.
