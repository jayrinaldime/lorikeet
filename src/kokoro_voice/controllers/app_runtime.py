"""Embedded .app lifecycle, plugin installer, Chrome extension & Login Item helpers."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import plistlib
import secrets
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

log = logging.getLogger(__name__)

APP_NAME = "KokoroVoice"
LOGIN_AGENT_LABEL = "com.user.kokoro-voice"
DEFAULT_APP_BUNDLE = Path("/Applications/KokoroVoice.app")
DEFAULT_PLUGIN_DEST = Path.home() / ".gemini" / "config" / "plugins" / "kokoro-voice"
DEFAULT_TOKEN_PATH = Path.home() / ".kokoro-tts" / "token"
DEFAULT_LOG_PATH = Path.home() / "Library" / "Logs" / "KokoroVoice.log"
DEFAULT_HF_CACHE = (
    Path.home() / "Library" / "Application Support" / "KokoroVoice" / "hf_cache"
)


def is_embedded_app(env: Mapping[str, str] | None = None) -> bool:
    """Return True when running inside the packaged KokoroVoice.app launcher."""
    source = os.environ if env is None else env
    return source.get("KOKORO_EMBEDDED") == "1"


def get_resources_dir(env: Mapping[str, str] | None = None) -> Path | None:
    """Return Contents/Resources when running inside KokoroVoice.app."""
    source = os.environ if env is None else env
    explicit = source.get("KOKORO_RESOURCES_DIR")
    if explicit:
        return Path(explicit)
    # Fallback: .../KokoroVoice.app/Contents/Resources/app/kokoro_voice/controllers/app_runtime.py
    for parent in Path(__file__).resolve().parents:
        if parent.name == "Resources" and parent.parent.name == "Contents":
            return parent
    return None


def get_app_executable(resources: Path | None = None) -> Path:
    """Resolve the .app bundle Mach-O launcher path."""
    res = resources if resources is not None else get_resources_dir()
    if res is not None:
        candidate = res.parent / "MacOS" / APP_NAME
        if candidate.exists():
            return candidate
    return DEFAULT_APP_BUNDLE / "Contents" / "MacOS" / APP_NAME


def get_chrome_extension_dir(resources: Path | None = None) -> Path | None:
    """Locate the bundled Chrome extension folder (or repo copy in dev)."""
    res = resources if resources is not None else get_resources_dir()
    if res is not None:
        bundled = res / "extension"
        if bundled.is_dir():
            return bundled
    # Dev repo fallback: .../src/kokoro_voice/controllers/app_runtime.py -> repo root
    repo_root = Path(__file__).resolve().parents[3]
    repo_ext = repo_root / "extension"
    if repo_ext.is_dir():
        return repo_ext
    return None


def get_plugin_source_dir(resources: Path | None = None) -> Path | None:
    """Locate the bundled Antigravity plugin template directory."""
    res = resources if resources is not None else get_resources_dir()
    if res is not None:
        bundled = res / "app" / "plugin"
        if bundled.is_dir():
            return bundled
    repo_root = Path(__file__).resolve().parents[3]
    repo_plugin = repo_root / "deploy" / "plugin"
    if repo_plugin.is_dir():
        return repo_plugin
    return None


def ensure_api_token(path: Path = DEFAULT_TOKEN_PATH) -> str:
    """Ensure ~/.kokoro-tts/token exists with 0600 permissions and return it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    if path.exists():
        existing = path.read_text(encoding="utf-8").strip()
        if existing:
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            return existing
    return rotate_api_token(path)


def rotate_api_token(path: Path = DEFAULT_TOKEN_PATH) -> str:
    """Generate and persist a fresh API token with 0600 permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    token = secrets.token_urlsafe(32)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (token + "\n").encode("utf-8"))
    finally:
        os.close(fd)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return token


class ServerProcessManager:
    """Manages kokoro_voice.server as a child subprocess for embedded .app mode."""

    def __init__(
        self,
        *,
        python_executable: str | None = None,
        app_dir: Path | None = None,
        log_path: Path = DEFAULT_LOG_PATH,
        hf_cache_dir: Path = DEFAULT_HF_CACHE,
        token_path: Path = DEFAULT_TOKEN_PATH,
        popen_factory=subprocess.Popen,
    ):
        res = get_resources_dir()
        if python_executable is not None:
            self.python_executable = python_executable
        elif res is not None and (res / "venv" / "bin" / "python3").exists():
            self.python_executable = str(res / "venv" / "bin" / "python3")
        else:
            self.python_executable = sys.executable
        if app_dir is None:
            self.app_dir = (
                res / "app" if res is not None else Path(__file__).resolve().parents[2]
            )
        else:
            self.app_dir = Path(app_dir)
        self.log_path = Path(log_path)
        self.hf_cache_dir = Path(hf_cache_dir)
        self.token_path = Path(token_path)
        self._popen = popen_factory
        self.proc = None
        self._log_fh = None

    def is_running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def build_env(self, base_env: Mapping[str, str] | None = None) -> dict[str, str]:
        env = dict(os.environ if base_env is None else base_env)
        env["HF_HOME"] = str(self.hf_cache_dir)
        existing_pp = env.get("PYTHONPATH", "")
        app_str = str(self.app_dir)
        if existing_pp:
            parts = existing_pp.split(os.pathsep)
            if app_str not in parts:
                env["PYTHONPATH"] = f"{app_str}{os.pathsep}{existing_pp}"
        else:
            env["PYTHONPATH"] = app_str
        env.setdefault("PYTHONUNBUFFERED", "1")
        return env

    def start(self):
        if self.is_running():
            return self.proc
        ensure_api_token(self.token_path)
        self.hf_cache_dir.mkdir(parents=True, exist_ok=True)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log_fh = open(self.log_path, "ab")  # noqa: SIM115
        cmd = [self.python_executable, "-m", "kokoro_voice.server"]
        log.info("Starting embedded server: %s", cmd)
        self.proc = self._popen(
            cmd,
            cwd=str(self.app_dir),
            stdout=self._log_fh,
            stderr=self._log_fh,
            env=self.build_env(),
        )
        return self.proc

    def stop(self, timeout: float = 3.0) -> None:
        proc = self.proc
        self.proc = None
        if proc is not None and proc.poll() is None:
            log.info("Stopping embedded server (pid=%s)", getattr(proc, "pid", "?"))
            try:
                proc.terminate()
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                log.warning("Server did not exit in %.1fs; killing", timeout)
                proc.kill()
                with contextlib.suppress(subprocess.TimeoutExpired, OSError):
                    proc.wait(timeout=1.0)
            except Exception:
                log.exception("Error stopping embedded server")
        if self._log_fh is not None:
            with contextlib.suppress(OSError):
                self._log_fh.close()
            self._log_fh = None

    def restart(self, timeout: float = 3.0):
        self.stop(timeout=timeout)
        return self.start()


def install_antigravity_plugin(
    plugin_src: Path,
    dest_dir: Path | None = None,
    *,
    python_executable: str | None = None,
    app_dir: Path | None = None,
    python_home: Path | str | None = None,
    home: Path | None = None,
) -> Path:
    """Install deploy/plugin into ~/.gemini/config/plugins/kokoro-voice/."""
    home_dir = Path.home() if home is None else Path(home)
    dest = (
        Path(dest_dir)
        if dest_dir is not None
        else home_dir / ".gemini" / "config" / "plugins" / "kokoro-voice"
    )
    src = Path(plugin_src)
    if not src.is_dir():
        raise FileNotFoundError(f"Plugin source directory not found: {src}")

    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)

    hooks_path = dest / "hooks.json"
    if hooks_path.exists():
        if python_executable is not None and app_dir is not None:
            norm_app_dir = os.path.normpath(str(app_dir))
            norm_py_exe = os.path.normpath(str(python_executable))
            resolved_py_home: str | None
            if python_home is not None:
                resolved_py_home = os.path.normpath(str(python_home))
            else:
                sibling_py = Path(norm_app_dir).parent / "python"
                resolved_py_home = (
                    str(sibling_py) if sibling_py.is_dir() else os.environ.get("PYTHONHOME")
                )
            env_prefix = f'PYTHONHOME="{resolved_py_home}" ' if resolved_py_home else ""
            command = (
                f'{env_prefix}PYTHONPATH="{norm_app_dir}" "{norm_py_exe}" '
                "-m kokoro_voice.speak_hook"
            )
            data = json.loads(hooks_path.read_text(encoding="utf-8"))
            stop_hooks = data.get("kokoro-voice", {}).get("Stop", [])
            for entry in stop_hooks:
                if entry.get("type") == "command":
                    entry["command"] = command
            hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        else:
            raw = hooks_path.read_text(encoding="utf-8")
            hooks_path.write_text(
                raw.replace("__HOME__", str(home_dir)), encoding="utf-8"
            )
    return dest


def login_item_plist_path(home: Path | None = None) -> Path:
    home_dir = Path.home() if home is None else Path(home)
    return home_dir / "Library" / "LaunchAgents" / f"{LOGIN_AGENT_LABEL}.plist"


def is_login_item_enabled(home: Path | None = None) -> bool:
    return login_item_plist_path(home).exists()


def set_login_item_enabled(
    enabled: bool,
    *,
    executable_path: Path | str | None = None,
    home: Path | None = None,
) -> bool:
    """Create or remove the LaunchAgent plist for Launch at Login."""
    plist_path = login_item_plist_path(home)
    if not enabled:
        if plist_path.exists():
            plist_path.unlink()
        return False

    exe = str(executable_path if executable_path is not None else get_app_executable())
    plist_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "Label": LOGIN_AGENT_LABEL,
        "ProgramArguments": [exe],
        "RunAtLoad": True,
        "KeepAlive": False,
        "StandardOutPath": str(
            (Path.home() if home is None else Path(home))
            / "Library"
            / "Logs"
            / "KokoroVoice.log"
        ),
        "StandardErrorPath": str(
            (Path.home() if home is None else Path(home))
            / "Library"
            / "Logs"
            / "KokoroVoice.log"
        ),
    }
    with open(plist_path, "wb") as fh:
        plistlib.dump(payload, fh)
    return True
