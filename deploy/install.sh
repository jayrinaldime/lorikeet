#!/bin/bash
# Installs the Kokoro TTS service (launchd) and the Antigravity plugin from this repo.
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
RT="$HOME/.local/share/kokoro-tts"
PLUGIN="$HOME/.gemini/config/plugins/kokoro-voice"
PLIST="$HOME/Library/LaunchAgents/com.user.kokoro-tts.plist"
DOMAIN="gui/$(id -u)"

echo "==> Runtime -> $RT"
mkdir -p "$RT" "$HOME/.local/bin" "$HOME/Library/Logs" "$HOME/Library/LaunchAgents"
rm -rf "$RT/kokoro_voice"
cp -R "$SRC/src/kokoro_voice" "$RT/kokoro_voice"
# Clean up legacy top-level modules from pre-package installs.
rm -f "$RT/server.py" "$RT/kokoro_client.py" "$RT/speak_hook.py" "$RT/hotkeys.py" \
      "$RT/hotkey_recorder.py" "$RT/selection.py" "$RT/context_mute.py" \
      "$RT/menubar.py" "$RT/pronunciations.py"
cp "$SRC/pyproject.toml" "$SRC/uv.lock" "$RT/"
cp "$SRC/deploy/kokoro" "$RT/kokoro" && chmod +x "$RT/kokoro"
ln -sf "$RT/kokoro" "$HOME/.local/bin/kokoro"
(cd "$RT" && uv sync --python 3.12)

echo "==> Pre-downloading model + all voices (so no network is needed later)"
"$RT/.venv/bin/python" - <<'EOF'
from huggingface_hub import snapshot_download
snapshot_download("hexgrad/Kokoro-82M", allow_patterns=["config.json", "kokoro-v1_0.pth", "voices/*.pt"])
EOF

echo "==> API token -> $HOME/.kokoro-tts/token"
mkdir -p "$HOME/.kokoro-tts"
chmod 700 "$HOME/.kokoro-tts"
if [ ! -s "$HOME/.kokoro-tts/token" ]; then
  "$RT/.venv/bin/python" - <<'EOF'
import os, secrets
from pathlib import Path
path = Path.home() / ".kokoro-tts" / "token"
token = secrets.token_urlsafe(32)
fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
try:
    os.write(fd, (token + "\n").encode("utf-8"))
finally:
    os.close(fd)
os.chmod(path, 0o600)
EOF
else
  chmod 600 "$HOME/.kokoro-tts/token"
fi

echo "==> launchd service"
sed "s|__HOME__|$HOME|g" "$SRC/deploy/com.user.kokoro-tts.plist" > "$PLIST"
launchctl bootout "$DOMAIN/com.user.kokoro-tts" 2>/dev/null || true; sleep 2
launchctl bootstrap "$DOMAIN" "$PLIST"

echo "==> Menu bar icon"
MB="$HOME/Library/LaunchAgents/com.user.kokoro-menubar.plist"
sed "s|__HOME__|$HOME|g" "$SRC/deploy/com.user.kokoro-menubar.plist" > "$MB"
launchctl bootout "$DOMAIN/com.user.kokoro-menubar" 2>/dev/null || true; sleep 2
launchctl bootstrap "$DOMAIN" "$MB"

echo "==> Antigravity plugin -> $PLUGIN"
mkdir -p "$PLUGIN"
cp -R "$SRC/deploy/plugin/." "$PLUGIN/"
sed -i '' "s|__HOME__|$HOME|g" "$PLUGIN/hooks.json"

echo "==> macOS Quick Action Service -> $HOME/Library/Services/Speak with Kokoro.workflow"
mkdir -p "$HOME/Library/Services"
rm -rf "$HOME/Library/Services/Speak with Kokoro.workflow"
cp -R "$SRC/deploy/services/Speak with Kokoro.workflow" "$HOME/Library/Services/"
/System/Library/CoreServices/pbs -update 2>/dev/null || true

echo "Done. Try: kokoro status   (model takes ~10s to load)"
