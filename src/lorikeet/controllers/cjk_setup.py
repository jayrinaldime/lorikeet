"""On-demand installer for optional Japanese & Mandarin (CJK) TTS support.

Installs ``misaki[ja]`` / ``misaki[zh]`` and the MeCab/UniDic dictionary into
a user-writable directory (``~/Library/Application Support/Lorikeet/cjk``) so
the signed ``Lorikeet.app`` bundle stays slim and untouched.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import urllib.request
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_CJK_DIR = Path.home() / "Library" / "Application Support" / "Lorikeet" / "cjk"
PIP_PYZ_URL = "https://bootstrap.pypa.io/pip/pip.pyz"
CJK_PACKAGES = ("misaki[ja]", "misaki[zh]")


def ensure_cjk_on_sys_path(cjk_dir: Path = DEFAULT_CJK_DIR) -> bool:
    """Add the user-writable CJK site-packages dir to ``sys.path`` if present."""
    if not cjk_dir.is_dir():
        return False
    target = str(cjk_dir)
    if target not in sys.path:
        sys.path.append(target)
    return True


def _check_unidic_dir(dicdir: Path) -> bool:
    return (dicdir / "mecabrc").is_file()


def is_ja_dict_installed(cjk_dir: Path = DEFAULT_CJK_DIR) -> bool:
    """Return True when ``unidic`` and its MeCab/UniDic dictionary are ready."""
    ensure_cjk_on_sys_path(cjk_dir)
    # Direct filesystem check for the user-writable CJK dir (handles freshly installed files
    # without needing to reload an already-cached failed import).
    if _check_unidic_dir(cjk_dir / "unidic" / "dicdir"):
        return True
    try:
        import unidic  # type: ignore[import-not-found]

        return _check_unidic_dir(Path(unidic.DICDIR))
    except Exception:
        return False


def _download_pip_pyz(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    tmp = dest.with_suffix(".tmp")
    urllib.request.urlretrieve(PIP_PYZ_URL, str(tmp))
    tmp.replace(dest)
    return dest


def _resolve_python_exe(explicit: str | None = None) -> tuple[str, dict[str, str]]:
    """Return ``(python_exe, extra_env)``.

    Inside ``Lorikeet.app``, ``sys.executable`` is the Mach-O launcher binary
    (which ignores argv and opens a second menu bar instance). Use the embedded
    ``Resources/venv/bin/python3`` instead.
    """
    if explicit:
        return explicit, {}
    try:
        from .app_runtime import get_resources_dir, is_embedded_app

        res = get_resources_dir() if is_embedded_app() else None
        if res is not None:
            venv_py = res / "venv" / "bin" / "python3"
            py_home = res / "python"
            if venv_py.is_file():
                extra: dict[str, str] = {}
                if py_home.is_dir():
                    extra["PYTHONHOME"] = str(py_home)
                site_dir = res / "venv" / "lib" / "python3.12" / "site-packages"
                if site_dir.is_dir():
                    extra["PYTHONPATH"] = str(site_dir)
                return str(venv_py), extra
    except Exception:
        pass
    return sys.executable, {}


def _build_env(cjk_dir: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    if extra:
        env.update(extra)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    existing = env.get("PYTHONPATH", "")
    parts = [str(cjk_dir)]
    if existing:
        parts.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(parts)
    return env


def install_japanese_dict(
    cjk_dir: Path = DEFAULT_CJK_DIR,
    *,
    python_exe: str | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> None:
    """Install CJK extras and download the Japanese UniDic dictionary (~526 MB).

    Writes only into ``cjk_dir`` (never modifying the signed ``.app`` bundle).
    Raises ``RuntimeError`` with a readable message on failure.
    """
    py, extra_env = _resolve_python_exe(python_exe)
    cjk_dir.mkdir(parents=True, exist_ok=True)
    env = _build_env(cjk_dir, extra_env)

    def _notify(msg: str) -> None:
        log.info("CJK setup: %s", msg)
        if on_progress is not None:
            on_progress(msg)

    pip_pyz = cjk_dir.parent / "pip.pyz"
    if not _check_unidic_dir(cjk_dir / "unidic" / "dicdir"):
        # Step 1: Ensure misaki[ja] and misaki[zh] are installed in cjk_dir
        needs_pkgs = not (cjk_dir / "unidic" / "__init__.py").is_file()
        if needs_pkgs:
            _notify("Downloading installer…")
            try:
                _download_pip_pyz(pip_pyz)
            except Exception as exc:
                raise RuntimeError(f"Could not download pip bootstrap: {exc}") from exc

            _notify("Installing CJK packages…")
            res = subprocess.run(
                [
                    py,
                    str(pip_pyz),
                    "install",
                    "--no-warn-script-location",
                    "--upgrade",
                    "--target",
                    str(cjk_dir),
                    *CJK_PACKAGES,
                ],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if res.returncode != 0:
                tail = (res.stderr or res.stdout or "").strip().splitlines()[-3:]
                raise RuntimeError(
                    "Package install failed: "
                    + (" ".join(tail) or f"exit {res.returncode}")
                )

        # Step 2: Download the UniDic dictionary (~526 MB)
        _notify("Downloading dictionary (~526 MB)…")
        res = subprocess.run(
            [py, "-m", "unidic", "download"],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode != 0:
            tail = (res.stderr or res.stdout or "").strip().splitlines()[-3:]
            raise RuntimeError(
                "Dictionary download failed: "
                + (" ".join(tail) or f"exit {res.returncode}")
            )

    ensure_cjk_on_sys_path(cjk_dir)
    if not is_ja_dict_installed(cjk_dir):
        raise RuntimeError(
            "Japanese dictionary download finished, but mecabrc was not found."
        )
    _notify("Japanese dictionary installed.")
