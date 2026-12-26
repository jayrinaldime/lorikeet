# Feature Priority Queue

Unimplemented features ordered by **priority**, **daily impact**, **effort**, and **dependencies**. Remove items once they ship (completed roadmap specs live in [`done/`](done/README.md)).

## Phase 2 — Playback Features, Filtering & Safety Net

9. [ ] **[Smarter Whole-Reply Filtering](smart-whole-reply-filtering.md)** (`Medium`, small)
   - Collapse noisy code blocks, stack traces, JSON blobs, long paths, and URLs in whole-reply mode.

20. [x] **[Expanded Playback Speed Range (0.25× – 3×)](done/expanded-speed-range.md)** (`Medium`, small)
    - Expand speed presets to `[0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]` and bounds to `[0.25, 3.0]` across `menubar.py`, `models/settings.py`, and the Settings → General tab (two-row preset layout).

18. [x] **[CJK (Chinese & Japanese) Text Handling & Voices](done/cjk-language-support.md)** (`Medium`, medium)
    - Support Kokoro's native `j` (Japanese) and `z` (Mandarin Chinese) pipelines via script-based auto-switching on mixed-language text (e.g., Reddit threads via the Chrome extension).
    - Add a user-selectable **skip CJK** mode (`auto` vs. `skip`) to omit Japanese/Chinese altogether when preferred — and as an automatic fallback when `misaki[ja]`/`misaki[zh]` aren't installed so English pipelines stop repeating *"Chinese character"*.

## Phase 3 — Quality-of-Life Extras, New Surfaces & Distribution

14. [ ] **[Save Spoken Text / Selection as MP3](save-to-mp3.md)** (`Low`, medium)
    - Export text or the last reply as an MP3 reusing the existing `epub2audio.py` / `pdf2audio.py` pipeline.

19. [x] **[Chrome Extension: Progressive Auto-Scroll](done/chrome-extension-auto-scroll.md)** (`Medium`, medium)
    - Opt-in scroll-as-you-read streaming mode with live sentence-level highlighting (`CSS.highlights`), item deduplication, `GET /health` queue backpressure, and stop/max-item safety rails.

21. [x] **[Per-Project & Per-Browser Voices](done/per-project-voices.md)** (`Medium`, medium)
    - Automatically assign distinct high-contrast English voices per Antigravity workspace with manual overrides in Settings → Projects & CLI, plus a per-browser voice selector in the Chrome/Brave/Edge extension popup (`GET /voices`).
