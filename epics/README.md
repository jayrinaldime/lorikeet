# Epics & Stories

Structured implementation breakdown for items in [`roadmap/PRIORITY.md`](../roadmap/PRIORITY.md) (plus completed epics in [`done/`](done/README.md)). Each epic subfolder contains:
- `EPIC.md` — Goal, technical design, dependencies, testing plan, and story index.
- `stories/` — Individual sub-task stories with acceptance criteria and tests.

## Phase 1 — High-Priority Daily-Use Wins

| # | Epic | Priority | Size | Dependencies | Status |
|---|---|---|---|---|---|
| 01 | [Mute Stops Immediately & Rejects Requests](done/01-mute-stops-immediately/EPIC.md) | High | Small | None | Done |
| 02 | [Global Hotkeys (Stop & Mute Toggle)](done/02-global-hotkeys/EPIC.md) | High | Small–Medium | 01 | Done |
| 03 | [Speak Selected Text Hotkey](done/03-speak-selected-text-hotkey/EPIC.md) | High | Small–Medium | 02 | Done |
| 04 | [Custom Pronunciation Dictionary](done/04-pronunciation-dictionary/EPIC.md) | High | Small–Medium | None | Done |

## Phase 2 — Playback Features, Filtering & Safety Net

| # | Epic | Priority | Size | Dependencies |
|---|---|---|---|---|
| 05 | [Hook & Queue Improvements](done/05-hook-and-queue-improvements/EPIC.md) | Medium | Small | 01 | Done |
| 06 | [Speak Clipboard Hotkey](done/06-speak-clipboard-hotkey/EPIC.md) | Medium | Small | 02 | Done |
| 07 | [True Pause / Resume](done/07-true-pause-resume/EPIC.md) | Medium | Small–Medium | None | Done |
| 08 | [Rewind / Re-read Recent Speech](done/08-rewind-replay/EPIC.md) | Medium | Medium | None | Done |
| 09 | [Smarter Whole-Reply Filtering](09-smart-whole-reply-filtering/EPIC.md) | Medium | Small | 04 (clean ordering in `clean_text`) |
| 10 | [Tests & Hardening](done/10-tests-and-hardening/EPIC.md) | Medium | Medium | Start `pytest` setup alongside Phase 1 | Done |
| 17 | [Menu Bar Hotkey Recorder UI](done/17-hotkey-recorder-ui/EPIC.md) | Medium | Small | 02 | Done |
| 18 | [CJK (Chinese & Japanese) Text Handling & Voices](done/18-cjk-language-support/EPIC.md) | Medium | Medium | None | Done |
| 20 | [Expanded Playback Speed Range (0.25× – 3×)](done/20-expanded-speed-range/EPIC.md) | Medium | Small | 11 | Done |

## Phase 3 — Quality-of-Life Extras, New Surfaces & Distribution

| # | Epic | Priority | Size | Dependencies |
|---|---|---|---|---|
| 11 | [Speed Up / Slow Down Hotkeys](done/11-speed-control-hotkeys/EPIC.md) | Low | Small | 02 | Done |
| 12 | [Per-Source Voices](done/12-per-source-voices/EPIC.md) | Low | Small | None | Done |
| 13 | [Auto-Mute (Calls, Focus & Lock Screen)](done/13-auto-mute-context/EPIC.md) | Low | Medium | 01 | Done |
| 14 | [Save Spoken Text / Selection as MP3](14-save-to-mp3/EPIC.md) | Low | Medium | 04 (optional) |
| 15 | [Chrome Extension (Read Web Pages Aloud)](done/15-chrome-extension/EPIC.md) | Medium | Large | 04, 10 | Done |
| 16 | [macOS Drag-and-Drop `.app` / `.dmg` Packaging](done/16-macos-packaging/EPIC.md) | Low | Large | Core features settled | Done |
| 19 | [Chrome Extension — Progressive Auto-Scroll](done/19-chrome-extension-auto-scroll/EPIC.md) | Medium | Medium | 15 | Done |
| 21 | [Per-Project & Per-Browser Voices](done/21-per-project-voices/EPIC.md) | Medium | Medium | 12, 15 | Done |
