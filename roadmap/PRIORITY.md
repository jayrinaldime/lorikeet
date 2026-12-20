# Feature Priority Queue

Unimplemented features ordered by **priority**, **daily impact**, **effort**, and **dependencies**. Remove items once they ship (completed roadmap specs live in [`done/`](done/README.md)).

## Phase 2 — Playback Features, Filtering & Safety Net

9. [ ] **[Smarter Whole-Reply Filtering](smart-whole-reply-filtering.md)** (`Medium`, small)
   - Collapse noisy code blocks, stack traces, JSON blobs, long paths, and URLs in whole-reply mode.

18. [x] **[CJK (Chinese & Japanese) Text Handling & Voices](done/cjk-language-support.md)** (`Medium`, medium)
    - Support Kokoro's native `j` (Japanese) and `z` (Mandarin Chinese) pipelines via script-based auto-switching on mixed-language text (e.g., Reddit threads via the Chrome extension).
    - Add a user-selectable **skip CJK** mode (`auto` vs. `skip`) to omit Japanese/Chinese altogether when preferred — and as an automatic fallback when `misaki[ja]`/`misaki[zh]` aren't installed so English pipelines stop repeating *"Chinese character"*.

## Phase 3 — Quality-of-Life Extras, New Surfaces & Distribution

14. [ ] **[Save Spoken Text / Selection as MP3](save-to-mp3.md)** (`Low`, medium)
    - Export text or the last reply as an MP3 reusing the existing `epub2audio.py` / `pdf2audio.py` pipeline.

19. [ ] **[Chrome Extension: Progressive Auto-Scroll](chrome-extension-auto-scroll.md)** (`Medium`, medium)
    - Opt-in scroll-as-you-read streaming mode for lazy-loaded/infinite-scroll pages (e.g., Reddit threads) with item deduplication, `GET /health` queue backpressure, and stop/max-item safety rails.
