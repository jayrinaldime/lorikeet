#!/bin/bash
# Installs the Lorikeet service (launchd) and the Antigravity plugin from this repo.
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
RT="$HOME/.local/share/lorikeet"
PLUGIN="$HOME/.gemini/config/plugins/lorikeet"
PLIST="$HOME/Library/LaunchAgents/com.user.lorikeet-tts.plist"
DOMAIN="gui/$(id -u)"

echo "==> Runtime -> $RT"
mkdir -p "$RT" "$HOME/.local/bin" "$HOME/Library/Logs" "$HOME/Library/LaunchAgents"
rm -rf "$RT/lorikeet"
cp -R "$SRC/src/lorikeet" "$RT/lorikeet"
# Clean up legacy top-level modules from pre-package installs.
rm -f "$RT/server.py" "$RT/lorikeet_client.py" "$RT/speak_hook.py" "$RT/hotkeys.py" \
      "$RT/hotkey_recorder.py" "$RT/selection.py" "$RT/context_mute.py" \
      "$RT/menubar.py" "$RT/pronunciations.py"
cp "$SRC/pyproject.toml" "$SRC/uv.lock" "$RT/"
cp "$SRC/deploy/lorikeet" "$RT/lorikeet" && chmod +x "$RT/lorikeet"
ln -sf "$RT/lorikeet" "$HOME/.local/bin/lorikeet"
(cd "$RT" && uv sync --python 3.12)

echo "==> Pre-downloading model + all voices (so no network is needed later)"
"$RT/.venv/bin/python" - <<'EOF'
from huggingface_hub import snapshot_download
snapshot_download("hexgrad/Kokoro-82M", allow_patterns=["config.json", "kokoro-v1_0.pth", "voices/*.pt"])
EOF

echo "==> API token -> $HOME/.lorikeet/token"
mkdir -p "$HOME/.lorikeet"
chmod 700 "$HOME/.lorikeet"
if [ ! -s "$HOME/.lorikeet/token" ]; then
  "$RT/.venv/bin/python" - <<'EOF'
import os, secrets
from pathlib import Path
path = Path.home() / ".lorikeet" / "token"
token = secrets.token_urlsafe(32)
fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
try:
    os.write(fd, (token + "\n").encode("utf-8"))
finally:
    os.close(fd)
os.chmod(path, 0o600)
EOF
else
  chmod 600 "$HOME/.lorikeet/token"
fi

echo "==> launchd service"
sed "s|__HOME__|$HOME|g" "$SRC/deploy/com.user.lorikeet-tts.plist" > "$PLIST"
launchctl bootout "$DOMAIN/com.user.lorikeet-tts" 2>/dev/null || true; sleep 2
launchctl bootstrap "$DOMAIN" "$PLIST"

echo "==> Menu bar icon"
MB="$HOME/Library/LaunchAgents/com.user.lorikeet-menubar.plist"
sed "s|__HOME__|$HOME|g" "$SRC/deploy/com.user.lorikeet-menubar.plist" > "$MB"
launchctl bootout "$DOMAIN/com.user.lorikeet-menubar" 2>/dev/null || true; sleep 2
launchctl bootstrap "$DOMAIN" "$MB"

echo "==> Antigravity plugin -> $PLUGIN"
mkdir -p "$PLUGIN"
cp -R "$SRC/deploy/plugin/." "$PLUGIN/"
sed -i '' "s|__HOME__|$HOME|g" "$PLUGIN/hooks.json"

echo "==> macOS Quick Action Service -> $HOME/Library/Services/Speak with Lorikeet.workflow"
mkdir -p "$HOME/Library/Services"
rm -rf "$HOME/Library/Services/Speak with Lorikeet.workflow"
cp -R "$SRC/deploy/services/Speak with Lorikeet.workflow" "$HOME/Library/Services/"
/System/Library/CoreServices/pbs -update 2>/dev/null || true

echo "Done. Try: lorikeet status   (model takes ~10s to load)"
