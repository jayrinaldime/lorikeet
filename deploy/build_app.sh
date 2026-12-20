#!/bin/bash
# Builds a relocatable KokoroVoice.app and KokoroVoice.dmg using an embedded
# python-build-standalone runtime + .venv. Model weights (hexgrad/Kokoro-82M)
# are NOT bundled; they download on first launch into
# ~/Library/Application Support/KokoroVoice/hf_cache.
#
# Usage:
#   deploy/build_app.sh
#
# Optional env vars:
#   OUT_DIR=dist                    Output directory for .app and .dmg
#   PYTHON_VERSION=3.12             Python minor version
#   PBS_TAG=20250212                python-build-standalone release tag
#   PBS_PYTHON_FULL=3.12.9          Exact Python version inside PBS_TAG
#   PYTHON_TARBALL=/path/to.tar.gz  Use a local python-build-standalone archive
#   SKIP_DMG=1                      Only build KokoroVoice.app
set -euo pipefail

SRC="$(cd "$(dirname "$0")/.." && pwd)"
OUT_DIR="${OUT_DIR:-$SRC/dist}"
APP_NAME="KokoroVoice"
APP_VERSION="${APP_VERSION:-$(sed -n 's/^version = "\([^"]*\)"/\1/p' "$SRC/pyproject.toml" | head -n 1)}"
APP_VERSION="${APP_VERSION:-0.2.0}"
APP_DIR="$OUT_DIR/$APP_NAME.app"
CONTENTS="$APP_DIR/Contents"
MACOS_DIR="$CONTENTS/MacOS"
RES_DIR="$CONTENTS/Resources"
APP_RES="$RES_DIR/app"
PY_DIR="$RES_DIR/python"
VENV_DIR="$RES_DIR/venv"

PYTHON_VERSION="${PYTHON_VERSION:-3.12}"
PBS_TAG="${PBS_TAG:-20250212}"
PBS_PYTHON_FULL="${PBS_PYTHON_FULL:-3.12.9}"
SKIP_DMG="${SKIP_DMG:-0}"
SKIP_EXT_ZIP="${SKIP_EXT_ZIP:-0}"

ARCH="$(uname -m)"
case "$ARCH" in
  arm64)  PBS_ARCH="aarch64-apple-darwin" ;;
  x86_64) PBS_ARCH="x86_64-apple-darwin" ;;
  *)
    echo "Unsupported architecture: $ARCH" >&2
    exit 1
    ;;
esac

command -v uv >/dev/null || { echo "uv is required to build the relocatable venv" >&2; exit 1; }
command -v clang >/dev/null || { echo "clang (Xcode Command Line Tools) is required" >&2; exit 1; }

WORK="$(mktemp -d /tmp/kokoro-build.XXXXXX)"
trap 'rm -rf "$WORK"' EXIT

echo "==> Staging bundle skeleton at $APP_DIR"
rm -rf "$APP_DIR"
mkdir -p "$MACOS_DIR" "$APP_RES" "$PY_DIR"

echo "==> Copying kokoro_voice package and Antigravity plugin"
cp -R "$SRC/src/kokoro_voice" "$APP_RES/kokoro_voice"
find "$APP_RES/kokoro_voice" -name "__pycache__" -type d -exec rm -rf {} +
cp -R "$SRC/deploy/plugin" "$APP_RES/plugin"
cp "$SRC/pyproject.toml" "$SRC/uv.lock" "$APP_RES/"
if [ -f "$SRC/deploy/assets/AppIcon.icns" ]; then
  cp "$SRC/deploy/assets/AppIcon.icns" "$RES_DIR/AppIcon.icns"
fi

echo "==> Staging python-build-standalone ($PBS_ARCH)"
if [ -n "${PYTHON_TARBALL:-}" ]; then
  TARBALL="$PYTHON_TARBALL"
else
  TARBALL="$WORK/pbs.tar.gz"
  PBS_FILE="cpython-${PBS_PYTHON_FULL}+${PBS_TAG}-${PBS_ARCH}-install_only.tar.gz"
  PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/${PBS_FILE}"
  echo "    Downloading $PBS_URL"
  curl -fsSL "$PBS_URL" -o "$TARBALL"
fi
tar -xzf "$TARBALL" -C "$PY_DIR" --strip-components=1

echo "==> Creating relocatable .venv"
uv venv --relocatable --python "$PY_DIR/bin/python3" "$VENV_DIR"
UV_PROJECT_ENVIRONMENT="$VENV_DIR" uv sync \
  --project "$APP_RES" \
  --frozen \
  --no-dev \
  --no-install-project \
  --python "$VENV_DIR/bin/python3"

echo "==> Making venv symlinks & pyvenv.cfg strictly relative"
ln -sf "../../python/bin/python3" "$VENV_DIR/bin/python"
sed -i '' 's|^home = .*|home = ../python/bin|' "$VENV_DIR/pyvenv.cfg"

echo "==> Auditing venv relocatability (checking for absolute paths)"
if grep -qE '^home = /' "$VENV_DIR/pyvenv.cfg"; then
  echo "ERROR: Absolute path found in $VENV_DIR/pyvenv.cfg:" >&2
  cat "$VENV_DIR/pyvenv.cfg" >&2
  exit 1
fi
for link in "$VENV_DIR/bin/python" "$VENV_DIR/bin/python3"; do
  if [ -L "$link" ]; then
    target="$(readlink "$link")"
    case "$target" in
      /*)
        echo "ERROR: Absolute symlink: $link -> $target" >&2
        exit 1
        ;;
    esac
  fi
done
# Sanity check: ensure embedded python imports from inside the bundle using the same env the launcher sets.
PYTHONHOME="$PY_DIR" PYTHONPATH="$APP_RES:$VENV_DIR/lib/python${PYTHON_VERSION}/site-packages" \
  "$VENV_DIR/bin/python3" -c "import kokoro_voice.controllers.app_runtime"

echo "==> Compiling Mach-O launcher ($MACOS_DIR/$APP_NAME)"
cat > "$WORK/launcher.c" <<EOF
#include <dlfcn.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void (*py_init_fn)(void);
typedef int (*py_run_fn)(const char *);
typedef int (*py_finalize_fn)(void);

int main(void) {
    char raw_path[PATH_MAX];
    uint32_t size = sizeof(raw_path);
    if (_NSGetExecutablePath(raw_path, &size) != 0) {
        fprintf(stderr, "KokoroVoice: executable path too long\n");
        return 1;
    }
    char resolved[PATH_MAX];
    if (!realpath(raw_path, resolved)) {
        fprintf(stderr, "KokoroVoice: realpath failed\n");
        return 1;
    }
    char *slash = strrchr(resolved, '/');
    if (!slash) {
        return 1;
    }
    *slash = '\0';  // .../Contents/MacOS

    char res_dir[PATH_MAX];
    char py_home[PATH_MAX];
    char app_dir[PATH_MAX];
    char site_dir[PATH_MAX];
    char py_path[PATH_MAX * 2 + 2];
    char dylib_path[PATH_MAX];
    snprintf(res_dir, sizeof(res_dir), "%s/../Resources", resolved);
    snprintf(py_home, sizeof(py_home), "%s/python", res_dir);
    snprintf(app_dir, sizeof(app_dir), "%s/app", res_dir);
    snprintf(site_dir, sizeof(site_dir), "%s/venv/lib/python${PYTHON_VERSION}/site-packages", res_dir);
    snprintf(py_path, sizeof(py_path), "%s:%s", app_dir, site_dir);
    snprintf(dylib_path, sizeof(dylib_path), "%s/lib/libpython${PYTHON_VERSION}.dylib", py_home);

    setenv("KOKORO_EMBEDDED", "1", 1);
    setenv("KOKORO_RESOURCES_DIR", res_dir, 1);
    setenv("PYTHONHOME", py_home, 1);
    setenv("PYTHONPATH", py_path, 1);
    setenv("PYTHONNOUSERSITE", "1", 1);

    void *lib = dlopen(dylib_path, RTLD_NOW | RTLD_GLOBAL);
    if (!lib) {
        fprintf(stderr, "KokoroVoice: dlopen(%s) failed: %s\n", dylib_path, dlerror());
        return 1;
    }

    py_init_fn py_init = (py_init_fn)dlsym(lib, "Py_Initialize");
    py_run_fn py_run = (py_run_fn)dlsym(lib, "PyRun_SimpleString");
    py_finalize_fn py_finalize = (py_finalize_fn)dlsym(lib, "Py_FinalizeEx");
    if (!py_init || !py_run) {
        fprintf(stderr, "KokoroVoice: missing Python symbols\n");
        return 1;
    }

    py_init();
    int rc = py_run(
        "import sys\n"
        "from kokoro_voice.controllers import menubar\n"
        "menubar.configure_logging()\n"
        "menubar.KokoroBar().run()\n"
    );
    if (py_finalize) {
        py_finalize();
    }
    return rc == 0 ? 0 : 1;
}
EOF
clang -O2 -Wall -Wextra "$WORK/launcher.c" -o "$MACOS_DIR/$APP_NAME"

echo "==> Writing Info.plist"
cat > "$CONTENTS/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>en</string>
  <key>CFBundleExecutable</key>
  <string>KokoroVoice</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundleIdentifier</key>
  <string>com.user.kokoro-voice</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>KokoroVoice</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>${APP_VERSION}</string>
  <key>CFBundleVersion</key>
  <string>${APP_VERSION}</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>LSUIElement</key>
  <true/>
  <key>NSHighResolutionCapable</key>
  <true/>
</dict>
</plist>
EOF

echo "==> Ad-hoc signing $APP_DIR"
codesign --force --deep --sign - "$APP_DIR"

if [ "$SKIP_EXT_ZIP" != "1" ]; then
  EXT_ZIP="$OUT_DIR/kokoro-voice-extension.zip"
  echo "==> Packaging standalone Chrome extension zip at $EXT_ZIP"
  rm -f "$EXT_ZIP"
  (cd "$SRC/extension" && zip -qr "$EXT_ZIP" . -x "*.DS_Store")
  echo "Built: $EXT_ZIP"
fi

if [ "$SKIP_DMG" != "1" ]; then
  DMG_PATH="$OUT_DIR/$APP_NAME.dmg"
  DMG_STAGE="$WORK/dmg_stage"
  mkdir -p "$DMG_STAGE"
  cp -R "$APP_DIR" "$DMG_STAGE/"
  ln -s /Applications "$DMG_STAGE/Applications"
  echo "==> Creating DMG at $DMG_PATH"
  rm -f "$DMG_PATH"
  hdiutil create \
    -volname "$APP_NAME" \
    -srcfolder "$DMG_STAGE" \
    -ov \
    -format UDZO \
    "$DMG_PATH"
  echo "Built: $APP_DIR"
  echo "Built: $DMG_PATH"
else
  echo "Built: $APP_DIR"
fi
