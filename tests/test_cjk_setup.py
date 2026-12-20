"""Unit tests for the on-demand CJK / Japanese dictionary setup helper."""

import sys
from unittest.mock import MagicMock, patch

import pytest

from lorikeet.controllers import cjk_setup, server


def test_is_ja_dict_installed_false_when_missing(tmp_path):
    cjk_dir = tmp_path / "cjk"
    fake_unidic = MagicMock()
    fake_unidic.DICDIR = str(tmp_path / "empty_dicdir")
    with patch.dict(sys.modules, {"unidic": fake_unidic}):
        assert cjk_setup.is_ja_dict_installed(cjk_dir) is False


def test_is_ja_dict_installed_true_when_mecabrc_present(tmp_path):
    cjk_dir = tmp_path / "cjk"
    dicdir = cjk_dir / "unidic" / "dicdir"
    dicdir.mkdir(parents=True)
    (dicdir / "mecabrc").write_text("", encoding="utf-8")
    assert cjk_setup.is_ja_dict_installed(cjk_dir) is True


def test_install_japanese_dict_downloads_and_runs_steps(tmp_path):
    cjk_dir = tmp_path / "cjk"
    progress = []

    def fake_run(cmd, env, capture_output, text, check, **_kwargs):
        if "install" in cmd:
            init_file = cjk_dir / "unidic" / "__init__.py"
            init_file.parent.mkdir(parents=True, exist_ok=True)
            init_file.write_text("", encoding="utf-8")
        elif "download" in cmd:
            dicdir = cjk_dir / "unidic" / "dicdir"
            dicdir.mkdir(parents=True, exist_ok=True)
            (dicdir / "mecabrc").write_text("", encoding="utf-8")
        return MagicMock(returncode=0, stderr="", stdout="")

    def fake_download(dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"zipapp")
        return dest

    with (
        patch.object(cjk_setup, "_download_pip_pyz", side_effect=fake_download),
        patch.object(cjk_setup.subprocess, "run", side_effect=fake_run) as mock_run,
    ):
        cjk_setup.install_japanese_dict(
            cjk_dir, python_exe="/usr/bin/python3", on_progress=progress.append
        )

    assert mock_run.call_count == 2
    assert cjk_setup.is_ja_dict_installed(cjk_dir) is True
    assert any("Installed" in msg or "installed" in msg for msg in progress)


def test_install_japanese_dict_raises_on_pip_failure(tmp_path):
    cjk_dir = tmp_path / "cjk"
    with (
        patch.object(cjk_setup, "_download_pip_pyz", return_value=tmp_path / "pip.pyz"),
        patch.object(
            cjk_setup.subprocess,
            "run",
            return_value=MagicMock(returncode=1, stderr="network down", stdout=""),
        ),
    ):
        with pytest.raises(RuntimeError, match="Package install failed"):
            cjk_setup.install_japanese_dict(cjk_dir, python_exe="/usr/bin/python3")


def test_resolve_python_exe_prefers_embedded_venv_python(tmp_path):
    res = tmp_path / "Lorikeet.app" / "Contents" / "Resources"
    venv_py = res / "venv" / "bin" / "python3"
    py_home = res / "python"
    site_dir = res / "venv" / "lib" / "python3.12" / "site-packages"
    venv_py.parent.mkdir(parents=True)
    venv_py.write_text("", encoding="utf-8")
    py_home.mkdir(parents=True)
    site_dir.mkdir(parents=True)

    with (
        patch("lorikeet.controllers.app_runtime.is_embedded_app", return_value=True),
        patch("lorikeet.controllers.app_runtime.get_resources_dir", return_value=res),
    ):
        py, extra = cjk_setup._resolve_python_exe()

    assert py == str(venv_py)
    assert extra["PYTHONHOME"] == str(py_home)
    assert extra["PYTHONPATH"] == str(site_dir)


def test_server_reload_cjk_clears_unavailable_flags():
    server._unavailable_langs.update({"j", "z"})
    server._warned_cjk_langs.update({"j", "z"})
    resp = server.cmd_reload_cjk({})
    assert "ja_dict_installed" in resp
    assert "j" not in server._unavailable_langs
    assert "z" not in server._unavailable_langs
    assert "j" not in server._warned_cjk_langs
    assert "z" not in server._warned_cjk_langs
