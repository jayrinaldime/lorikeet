# Per-Source Voices

- **Status:** Idea
- **Priority:** Low

## Problem / Goal
When Kokoro speaks both Antigravity agent replies and manually triggered text (highlighted selections, clipboard, Chrome extension), using the same voice makes it harder to tell at a glance/ear *where* the speech came from.

## Proposal
- Extend `~/.kokoro-tts/settings.json` with optional per-source voice overrides (e.g., `voice_sources: {"reply": "af_heart", "selection": "bf_emma", "clipboard": "bm_george", "extension": "am_adam"}`), falling back to the default `voice` if unset.
- Pass an optional `source` field on `cmd_speak` / `cmd_reply` calls from [`speak_hook.py`](../speak_hook.py), selection/clipboard hotkeys, and the future [Chrome Extension](chrome-extension.md).
- Keep voice selection configurable in [`menubar.py`](../menubar.py) and `kokoro` CLI.

## Open Questions
- Expose per-source pickers in the menu bar submenu, or keep the menu minimal and configure overrides via CLI / `settings.json`?
