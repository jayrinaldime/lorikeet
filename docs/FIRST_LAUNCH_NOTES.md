# Lorikeet — First Install & Launch Notes

Checklist of everything required (and gotchas learned) when installing and launching **`Lorikeet.app`** for the first time on macOS.

## 1. Prerequisites
- **No `uv`, Python, or terminal required** for end users — `Lorikeet.dmg` / `Lorikeet.app` bundles Python 3.12.9 and all dependencies inside `Contents/Resources/`.
- **Internet connection** on first launch only, to download the default TTS model weights (~400 MB) into `~/Library/Application Support/Lorikeet/hf_cache`.

## 2. Upgrading from Old Kokoro Voice Installs
If the machine previously ran the older **Kokoro Voice** `launchd` install or `KokoroVoice.app`, unload and remove the old LaunchAgents first (otherwise macOS keeps relaunching the old menu bar icon):

```bash
uid="$(id -u)"
for label in com.user.kokoro-menubar com.user.kokoro-tts com.user.kokoro-voice; do
  launchctl bootout "gui/$uid/$label" 2>/dev/null || true
done
rm -f ~/Library/LaunchAgents/com.user.kokoro-{menubar,tts,voice}.plist
```

Optional cleanup once migrated:
- Old runtime & data: `~/.local/share/kokoro-tts`, `~/.kokoro-tts` *(copy `pronunciations.yaml` or `settings.json` to `~/.lorikeet/` first if you want to keep them)*
- Old Quick Action: `~/Library/Services/Speak with Kokoro.workflow`
- Old Antigravity plugin: `~/.gemini/config/plugins/kokoro-voice`

## 3. Installing & First Launch
1. Open `Lorikeet.dmg` and drag **Lorikeet.app** into `/Applications`.
2. Launch **Lorikeet** from `/Applications` or Spotlight.
   - Because local builds are **ad-hoc signed** (not notarized), Gatekeeper may prompt on first launch — allow it via **Right-click → Open** or **System Settings → Privacy & Security → Open Anyway**.
3. Wait for the first-launch model download to finish (~400 MB). Check `~/Library/Logs/Lorikeet.log` if the menu bar status stays on `"Starting…"`.
4. Confirm the official **Lorikeet** monochrome silhouette appears in the menu bar (adapts to light/dark mode; dims with a slash when muted).

## 4. Permissions (Optional, Feature-Specific)
Default playback, **Speak clipboard** (`⌃⌥V`), **Mute** (`⌃⌥M`), **Stop** (`⌃⌥S`), and speed hotkeys require **zero** special macOS permissions.

- **Speak selection (`⌃⌥R`):** Grant permission strictly to **`Lorikeet.app`** in **System Settings → Privacy & Security → Device Control and Data Access** (macOS 26+) or **Accessibility** (older macOS).
- **Focus / DND auto-mute (opt-in):** May require **Full Disk Access** to read `~/Library/DoNotDisturb/DB/Assertions.json`.

See [PERMISSIONS_AND_SETTINGS.md](PERMISSIONS_AND_SETTINGS.md) for the full matrix.

## 5. Post-Launch Setup (In `Settings…`)
- **General:** Choose speaking mode (`Summary only` / `Whole reply`), default voice, speed (`0.25×`–`3×`), and toggle **Launch at Login** if desired.
- **Integrations:**
  - Copy the API token (`~/.lorikeet/token`, `0600`) and paste it into the **Lorikeet** Chrome extension popup (`extension/` or `lorikeet-extension.zip`), then click **Save & check**.
  - Install the **Antigravity** plugin (`~/.gemini/config/plugins/lorikeet/`) if using Antigravity.
- **Japanese & Mandarin (CJK) — Optional:** If you install `misaki[ja]` into the embedded venv, remember to also run `python -m unidic download` (~526 MB) once for the MeCab/UniDic dictionary.
