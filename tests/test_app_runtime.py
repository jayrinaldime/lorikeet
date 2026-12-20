"""Unit tests for embedded .app lifecycle, plugin installer, extension & Login Item helpers."""

from __future__ import annotations

import json
import plistlib
import stat
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

from lorikeet.controllers.app_runtime import (
    ServerProcessManager,
    ensure_api_token,
    get_chrome_extension_dir,
    get_plugin_source_dir,
    install_antigravity_plugin,
    is_embedded_app,
    is_login_item_enabled,
    login_item_plist_path,
    rotate_api_token,
    set_login_item_enabled,
)


class _FakeProc:
    def __init__(self, *, pid: int = 1234, hang_on_terminate: bool = False):
        self.pid = pid
        self._alive = True
        self.terminated = False
        self.killed = False
        self._hang = hang_on_terminate

    def poll(self):
        return None if self._alive else 0

    def terminate(self):
        self.terminated = True
        if not self._hang:
            self._alive = False

    def kill(self):
        self.killed = True
        self._alive = False

    def wait(self, timeout=None):
        if self._alive:
            raise subprocess.TimeoutExpired(cmd="server", timeout=timeout or 0)
        return 0


def test_is_embedded_app():
    assert is_embedded_app({"LORIKEET_EMBEDDED": "1"}) is True
    assert is_embedded_app({"LORIKEET_EMBEDDED": "0"}) is False
    assert is_embedded_app({}) is False


def test_ensure_api_token_creates_and_reuses(tmp_path: Path):
    token_path = tmp_path / ".lorikeet" / "token"
    first = ensure_api_token(token_path)
    assert len(first) >= 20
    mode = stat.S_IMODE(token_path.stat().st_mode)
    assert mode == 0o600
    second = ensure_api_token(token_path)
    assert second == first
    rotated = rotate_api_token(token_path)
    assert len(rotated) >= 20
    assert rotated != first
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
    assert ensure_api_token(token_path) == rotated


def test_server_process_manager_start_restart_stop(tmp_path: Path):
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    log_path = tmp_path / "logs" / "Lorikeet.log"
    hf_cache = tmp_path / "hf_cache"
    token_path = tmp_path / "token"

    procs: list[_FakeProc] = []
    calls: list[tuple[list[str], dict]] = []

    def fake_popen(cmd, **kwargs):
        proc = _FakeProc(pid=100 + len(procs))
        procs.append(proc)
        calls.append((cmd, kwargs))
        return proc

    mgr = ServerProcessManager(
        python_executable="/fake/python3",
        app_dir=app_dir,
        log_path=log_path,
        hf_cache_dir=hf_cache,
        token_path=token_path,
        popen_factory=fake_popen,
    )

    mgr.start()
    assert mgr.is_running()
    assert len(calls) == 1
    cmd, kwargs = calls[0]
    assert cmd == ["/fake/python3", "-m", "lorikeet.server"]
    assert kwargs["env"]["HF_HOME"] == str(hf_cache)
    assert str(app_dir) in kwargs["env"]["PYTHONPATH"]
    assert token_path.exists()
    assert hf_cache.is_dir()

    # Starting while running is a no-op
    mgr.start()
    assert len(calls) == 1

    # Restart terminates old proc and starts a new one
    mgr.restart()
    assert procs[0].terminated is True
    assert len(calls) == 2
    assert mgr.is_running()

    mgr.stop()
    assert procs[1].terminated is True
    assert not mgr.is_running()


def test_server_process_manager_kills_on_timeout(tmp_path: Path):
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    hanging = _FakeProc(pid=999, hang_on_terminate=True)
    mgr = ServerProcessManager(
        python_executable="/fake/python3",
        app_dir=app_dir,
        log_path=tmp_path / "Lorikeet.log",
        hf_cache_dir=tmp_path / "hf_cache",
        token_path=tmp_path / "token",
        popen_factory=MagicMock(return_value=hanging),
    )
    mgr.start()
    mgr.stop(timeout=0.01)
    assert hanging.terminated is True
    assert hanging.killed is True
    assert not mgr.is_running()


def test_install_antigravity_plugin_standard_and_embedded(tmp_path: Path):
    src = tmp_path / "plugin_src"
    (src / "rules").mkdir(parents=True)
    (src / "plugin.json").write_text('{"name": "lorikeet"}\n', encoding="utf-8")
    (src / "rules" / "AGENTS.md").write_text("# Rule\n", encoding="utf-8")
    (src / "hooks.json").write_text(
        json.dumps(
            {
                "lorikeet": {
                    "Stop": [
                        {
                            "type": "command",
                            "command": "PYTHONPATH=__HOME__/.local/share/lorikeet __HOME__/.local/share/lorikeet/.venv/bin/python -m lorikeet.speak_hook",
                            "timeout": 5,
                        }
                    ]
                }
            }
        ),
        encoding="utf-8",
    )

    home = tmp_path / "home"
    home.mkdir()

    # Standard mode substitutes __HOME__
    dest = install_antigravity_plugin(src, home=home)
    hooks = json.loads((dest / "hooks.json").read_text(encoding="utf-8"))
    cmd = hooks["lorikeet"]["Stop"][0]["command"]
    assert "__HOME__" not in cmd
    assert str(home) in cmd

    # Embedded mode points to bundled python, app_dir, and PYTHONHOME
    py_home = tmp_path / "Contents" / "Resources" / "python"
    py_home.mkdir(parents=True)
    app_dir = tmp_path / "Contents" / "Resources" / "app"
    app_dir.mkdir(parents=True)
    py_exe = str(
        tmp_path
        / "Contents"
        / "MacOS"
        / ".."
        / "Resources"
        / "venv"
        / "bin"
        / "python3"
    )
    dest2 = install_antigravity_plugin(
        src,
        dest_dir=tmp_path / "embedded_plugin",
        python_executable=py_exe,
        app_dir=app_dir,
        home=home,
    )
    hooks2 = json.loads((dest2 / "hooks.json").read_text(encoding="utf-8"))
    cmd2 = hooks2["lorikeet"]["Stop"][0]["command"]
    assert f'PYTHONHOME="{py_home}"' in cmd2
    assert f'PYTHONPATH="{app_dir}"' in cmd2
    assert "MacOS/.." not in cmd2
    assert "-m lorikeet.speak_hook" in cmd2


def test_login_item_toggle(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    assert is_login_item_enabled(home) is False

    exe = "/Applications/Lorikeet.app/Contents/MacOS/Lorikeet"
    assert set_login_item_enabled(True, executable_path=exe, home=home) is True
    assert is_login_item_enabled(home) is True

    plist_path = login_item_plist_path(home)
    data = plistlib.loads(plist_path.read_bytes())
    assert data["ProgramArguments"] == [exe]
    assert data["RunAtLoad"] is True

    assert set_login_item_enabled(False, home=home) is False
    assert is_login_item_enabled(home) is False


def test_resource_lookup_bundled_and_dev(tmp_path: Path):
    res = tmp_path / "Lorikeet.app" / "Contents" / "Resources"
    (res / "extension").mkdir(parents=True)
    (res / "app" / "plugin").mkdir(parents=True)
    assert get_chrome_extension_dir(res) == res / "extension"
    assert get_plugin_source_dir(res) == res / "app" / "plugin"

    # Dev repo fallback finds repo's extension/ and deploy/plugin/
    repo_ext = get_chrome_extension_dir(tmp_path / "nonexistent")
    repo_plugin = get_plugin_source_dir(tmp_path / "nonexistent")
    assert repo_ext is not None and (repo_ext / "manifest.json").is_file()
    assert repo_plugin is not None and (repo_plugin / "hooks.json").is_file()
