# macOS Permissions, System Settings & Verification Guide

Most of **Kokoro Voice** runs with **zero special macOS permissions**. This guide lists exactly what permissions exist, where to find them in **System Settings**, and how to verify that everything is working properly.

---

## 1. Permission Matrix

| Feature | Permission Needed? | Notes |
|---|---|---|
| Background TTS service (`server.py`) | **None** | Local Unix socket (`~/.kokoro-tts/kokoro.sock`, `0600`) + `afplay`. |
| Menu bar icon (`menubar.py`) | **None** | Uses `rumps` and monochrome SF Symbols. |
| Antigravity Stop hook (`speak_hook.py`) | **None** | Reads conversation transcript and talks to the local socket. |
| Global hotkeys (Stop, Mute, Clipboard, Speed ±) | **None** | Uses Carbon `RegisterEventHotKey` (no Accessibility needed). |
| Hotkey Recorder UI | **None** | Uses an AppKit local key monitor inside the menu bar app. |
| Speak Clipboard (`⌃⌥V` / `kokoro say --clipboard`) | **None** | Reads plain text from `NSPasteboard`. |
| Speak with Kokoro (Quick Action Service) | **None** | Installed in `~/Library/Services/Speak with Kokoro.workflow`. |
| Pause / Resume & Rewind / Replay | **None** | Uses `SIGSTOP`/`SIGCONT` on `afplay` and an in-memory history buffer. |
| Per-source voices & pronunciation dictionary | **None** | Reads `~/.kokoro-tts/settings.json` and `pronunciations.yaml`. |
| Auto-mute: Screen lock | **None** | Subscribes to `NSDistributedNotificationCenter`. |
| Auto-mute: Active microphone (calls) | **None** | Queries CoreAudio device-running status (does **not** record audio). |
| Auto-mute: Focus / Do Not Disturb *(opt-in)* | **Optional** (`Full Disk Access`) | Best-effort read of `~/Library/DoNotDisturb/DB/Assertions.json`. Fails safely to inactive if denied. |
| Speak Selected Text hotkey (`KokoroVoice.app` only) | **Required for selection** (`Device Control and Data Access` / `Accessibility`) | Enabled automatically inside `KokoroVoice.app` so permission is scoped strictly to the app bundle instead of a shared `python3.12` binary. In the `launchd` install, use **Speak Clipboard** or the **Quick Action Service** instead. |

---

## 2. What to Check in macOS System Settings

Open **System Settings** (Apple menu → **System Settings…**) and check only the items relevant to what you use:

1. **General → Login Items & Extensions**
   - Under **Allow in the Background**, make sure the background items for Kokoro (`python3` / `com.user.kokoro-tts` / `com.user.kokoro-menubar`) are enabled. If macOS disables them, the service and menu bar icon will not auto-start after login or reboot.

2. **Sound → Output**
   - Confirm the intended output device (speakers/headphones) is selected and not muted, and that the output volume is up. Kokoro plays via `/usr/bin/afplay`.

3. **Keyboard → Keyboard Shortcuts → Services → Text**
   - Confirm **Speak with Kokoro** is checked if you want to right-click selected text in any app and choose **Services → Speak with Kokoro**.
   - You can also assign a keyboard shortcut directly to that Service here without needing Accessibility permission.

4. **Keyboard → Keyboard Shortcuts (Conflict Check)**
   - If a global hotkey fails to register (the recorder shows a "Shortcut Unavailable" warning), another app or macOS shortcut is already using that combination. Pick another shortcut in the menu bar under **Hotkeys**.

5. **Notifications** *(optional)*
   - If you want alerts when the service is unreachable (or similar notices), allow notifications for the menu bar app (`Python` / `Kokoro`).

6. **Privacy & Security → Full Disk Access** *(optional, only for Focus / DND auto-mute)*
   - On some macOS versions, reading `~/Library/DoNotDisturb/DB/Assertions.json` is restricted by TCC.
   - If **Auto-mute → Focus / Do Not Disturb** does not trigger, macOS is blocking read access; you can either grant Full Disk Access to the Python binary running `menubar.py` or leave Focus auto-mute turned off. The app will never crash either way.

7. **Privacy & Security → Device Control and Data Access** *(called **Accessibility** on older macOS — required only for **Speak selection** in `KokoroVoice.app`)*
   - Open directly with:
     ```bash
     open -a "System Settings" "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
     ```
   - Add `/Applications/KokoroVoice.app` with **`+`** (or drag it from Finder) and toggle it **on**.
   - **Ad-hoc signing note:** If you rebuild or re-sign `KokoroVoice.app` locally (`codesign --sign -`), macOS invalidates the previous approval hash even if the switch still looks on. Select **KokoroVoice**, click **`-`** to remove the stale entry, then re-add `/Applications/KokoroVoice.app` with **`+`**.
   - Do **not** grant this to `uv`'s shared `python3.12` binary if running the standalone `launchd` install.

8. **Menu Bar / Control Center**
   - On MacBooks with a notch, the Kokoro icon can be hidden if many menu bar icons are open. Quit or rearrange a few menu bar items (`Cmd`-drag) if the icon is missing.

---

## 3. How to Verify Everything Is Working

Run these checks after installing or updating with `./deploy/install.sh`:

### A. Automated health checks
```bash
# 1. Both LaunchAgents should be loaded (exit code 0, PID present for both)
launchctl list | grep kokoro

# 2. Service should respond with current voice, speed, mode, mute, and queue counts
kokoro status

# 3. Socket should exist and be owner-only (0600)
ls -la ~/.kokoro-tts/kokoro.sock

# 4. Run the automated test suite from the repo
uv run pytest -v
```

### B. Quick audio & feature checks
```bash
# Speak a test line directly
kokoro say "Kokoro is working."

# Test mute (stops immediately) and unmute
kokoro mute
kokoro say "You should not hear this."
kokoro unmute

# Test pause / resume / rewind
kokoro say "Testing pause and resume functionality with a slightly longer sentence."
kokoro pause
kokoro resume
kokoro history
kokoro replay 1

# Test clipboard speaking
printf "Clipboard check passed." | pbcopy
kokoro say --clipboard
```

### C. Global hotkeys & menu bar checks
1. **Menu bar icon:** Shows active icon (normal), faded with slash (muted), or faded (service offline). Queue count appears as a badge next to the icon while speaking.
2. **Stop (`⌃⌥S`):** Immediately stops audio and clears the queue.
3. **Mute (`⌃⌥M`):** Immediately stops audio and toggles mute.
4. **Speak clipboard (`⌃⌥V`):** Reads plain text currently on the clipboard.
5. **Speed up / Slow down (`⌃⌥=` / `⌃⌥-`):** Steps speed by `±0.25×` (clamped `0.5–2.5×`) and updates the menu bar checkmark.
6. **Hotkey Recorder:** Click **Hotkeys → \<action\>** to rebind any shortcut live (press `Esc` to cancel, `⌫` to clear).
7. **Auto-mute (Screen lock):** Lock the screen (`⌃⌘Q`) while speech is playing—audio stops immediately and stays muted until you unlock. Manual mute is never overwritten.

### D. Logs
If anything behaves unexpectedly:
```bash
kokoro logs                    # tail service log (~/Library/Logs/kokoro-tts.log)
tail -n 50 ~/Library/Logs/kokoro-menubar.log
```
