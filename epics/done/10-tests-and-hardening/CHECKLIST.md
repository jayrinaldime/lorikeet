# Epic 10: Reboot Recovery & 24-Hour Soak Test Checklist

Run these manual checks on macOS after deploying the updated runtime via `deploy/install.sh`.

## 1. Reboot Recovery
- [ ] Reboot the Mac.
- [ ] Verify both `launchd` agents start automatically:
  ```bash
  launchctl list | grep kokoro
  kokoro status
  ```
- [ ] Confirm the menu bar icon appears and reports the configured voice and speed.
- [ ] Trigger a test utterance (`kokoro say "Reboot check passed."`) and confirm audio plays cleanly.

## 2. 24-Hour Soak Test
- [ ] Record baseline RSS and temp file count:
  ```bash
  ps -o pid,rss,etime,command -p "$(pgrep -f kokoro-tts/server.py)"
  ls /tmp/*.wav 2>/dev/null | wc -l
  ```
- [ ] Use Kokoro normally for 24 hours (replies, selections/clipboard, mute/unmute, pause/resume, stop, replay).
- [ ] Re-check RSS memory and temp WAV files:
  - RSS remains stable (no unbounded growth).
  - No leftover `/tmp/*.wav` files remain when idle.
  - `kokoro status` responds promptly and queue counts return to `0`.

## 3. Optional Architecture Notes
- **`sounddevice` playback:** Deferred. Current `afplay` subprocess playback is reliable, zero-dependency, and supports `SIGSTOP`/`SIGCONT` pause/resume cleanly.
- **Idle model unload:** Deferred. Keeping weights warm in memory ensures low latency (~0.3–0.6s first chunk) on Apple Silicon. Revisit only if RSS pressure becomes noticeable during the soak test.
