"""Context-aware auto-mute helpers and macOS watchers (screen lock, mic, Focus/DND).

Auto-mute reasons are tracked separately from the user's manual ``muted`` flag so
leaving a call, unlocking the screen, or turning off Focus never overwrites manual mute.
"""

from __future__ import annotations

import ctypes
import json
import logging
import struct
import threading
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_PREFS_PATH = Path.home() / ".kokoro-tts" / "menubar.json"
DEFAULT_AUTO_MUTE_PREFS: dict[str, bool] = {
    "screen_lock": True,
    "mic": False,
    "focus": False,
}
FOCUS_ASSERTIONS_PATH = (
    Path.home() / "Library" / "DoNotDisturb" / "DB" / "Assertions.json"
)


class EffectiveMuteState:
    """Combines manual mute with a set of temporary auto-mute reasons."""

    def __init__(self, manual_muted: bool = False):
        self._lock = threading.Lock()
        self._manual_muted = bool(manual_muted)
        self._auto_reasons: set[str] = set()

    @property
    def manual_muted(self) -> bool:
        with self._lock:
            return self._manual_muted

    @property
    def reasons(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._auto_reasons))

    @property
    def is_muted(self) -> bool:
        with self._lock:
            return self._manual_muted or bool(self._auto_reasons)

    def set_manual(self, muted: bool) -> bool:
        """Update manual mute. Returns True if effective mute changed."""
        with self._lock:
            before = self._manual_muted or bool(self._auto_reasons)
            self._manual_muted = bool(muted)
            after = self._manual_muted or bool(self._auto_reasons)
            return before != after

    def set_reason(self, reason: str, active: bool) -> bool:
        """Toggle an auto-mute reason without touching manual_muted.

        Returns True if effective mute changed.
        """
        with self._lock:
            before = self._manual_muted or bool(self._auto_reasons)
            if active:
                self._auto_reasons.add(reason)
            else:
                self._auto_reasons.discard(reason)
            after = self._manual_muted or bool(self._auto_reasons)
            return before != after

    def clear_reasons(self) -> bool:
        """Remove all auto-mute reasons. Returns True if effective mute changed."""
        with self._lock:
            before = self._manual_muted or bool(self._auto_reasons)
            self._auto_reasons.clear()
            after = self._manual_muted or bool(self._auto_reasons)
            return before != after


def load_auto_mute_prefs(path: Path = DEFAULT_PREFS_PATH) -> dict[str, bool]:
    """Load auto-mute feature toggles from ``menubar.json``."""
    result = dict(DEFAULT_AUTO_MUTE_PREFS)
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return result
    if not isinstance(data, dict):
        return result
    configured = data.get("auto_mute")
    if not isinstance(configured, dict):
        return result
    for key in DEFAULT_AUTO_MUTE_PREFS:
        if isinstance(configured.get(key), bool):
            result[key] = configured[key]
    return result


def save_auto_mute_prefs(
    prefs: dict[str, bool], path: Path = DEFAULT_PREFS_PATH
) -> None:
    """Persist auto-mute feature toggles into ``menubar.json``, preserving other keys."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            data = {}
    except (OSError, json.JSONDecodeError):
        data = {}
    current = dict(DEFAULT_AUTO_MUTE_PREFS)
    if isinstance(data.get("auto_mute"), dict):
        for key in DEFAULT_AUTO_MUTE_PREFS:
            if isinstance(data["auto_mute"].get(key), bool):
                current[key] = data["auto_mute"][key]
    for key in DEFAULT_AUTO_MUTE_PREFS:
        if isinstance(prefs.get(key), bool):
            current[key] = prefs[key]
    data["auto_mute"] = current
    path.write_text(json.dumps(data, indent=2))


# ---------- Screen lock watcher (NSDistributedNotificationCenter) ----------
class ScreenLockWatcher:
    """Watches macOS screen lock/unlock distributed notifications."""

    def __init__(self, on_change: Callable[[bool], None]):
        self._on_change = on_change
        self._observer = None
        self._center = None

    def start(self) -> bool:
        if self._observer is not None:
            return True
        try:
            import objc
            from Foundation import NSDistributedNotificationCenter, NSObject

            on_change = self._on_change

            class _LockObserver(NSObject):
                def screenLocked_(self, _notification):
                    on_change(True)

                def screenUnlocked_(self, _notification):
                    on_change(False)

            observer = _LockObserver.alloc().init()
            center = NSDistributedNotificationCenter.defaultCenter()
            center.addObserver_selector_name_object_(
                observer,
                objc.selector(_LockObserver.screenLocked_, signature=b"v@:@"),
                "com.apple.screenIsLocked",
                None,
            )
            center.addObserver_selector_name_object_(
                observer,
                objc.selector(_LockObserver.screenUnlocked_, signature=b"v@:@"),
                "com.apple.screenIsUnlocked",
                None,
            )
            self._observer = observer
            self._center = center
            return True
        except Exception as exc:
            log.warning("Screen lock watcher unavailable: %s", exc)
            return False

    def stop(self) -> None:
        if self._center is not None and self._observer is not None:
            try:
                self._center.removeObserver_(self._observer)
            except Exception:
                pass
        self._observer = None
        self._center = None


# ---------- CoreAudio active microphone detection ----------
def _fourcc(code: str) -> int:
    return struct.unpack(">I", code.encode("ascii"))[0]


_COREAUDIO_FRAMEWORK = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
_AUDIO_OBJECT_SYSTEM = 1
_PROP_DEVICES = _fourcc("dev#")
_PROP_STREAMS = _fourcc("stm#")
_PROP_DEVICE_RUNNING_SOMEWHERE = _fourcc("gone")
_SCOPE_GLOBAL = _fourcc("glob")
_SCOPE_INPUT = _fourcc("inpt")
_ELEMENT_MAIN = 0


class _AudioObjectPropertyAddress(ctypes.Structure):
    _fields_ = [
        ("mSelector", ctypes.c_uint32),
        ("mScope", ctypes.c_uint32),
        ("mElement", ctypes.c_uint32),
    ]


def is_mic_active() -> bool:
    """Return True if any macOS audio input device is currently running."""
    try:
        ca = ctypes.CDLL(_COREAUDIO_FRAMEWORK)
        ca.AudioObjectGetPropertyDataSize.argtypes = [
            ctypes.c_uint32,
            ctypes.POINTER(_AudioObjectPropertyAddress),
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        ca.AudioObjectGetPropertyDataSize.restype = ctypes.c_int32

        ca.AudioObjectGetPropertyData.argtypes = [
            ctypes.c_uint32,
            ctypes.POINTER(_AudioObjectPropertyAddress),
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_void_p,
        ]
        ca.AudioObjectGetPropertyData.restype = ctypes.c_int32

        addr = _AudioObjectPropertyAddress(_PROP_DEVICES, _SCOPE_GLOBAL, _ELEMENT_MAIN)
        size = ctypes.c_uint32(0)
        if (
            ca.AudioObjectGetPropertyDataSize(
                _AUDIO_OBJECT_SYSTEM, ctypes.byref(addr), 0, None, ctypes.byref(size)
            )
            != 0
        ):
            return False
        count = size.value // ctypes.sizeof(ctypes.c_uint32)
        if count == 0:
            return False
        devices = (ctypes.c_uint32 * count)()
        if (
            ca.AudioObjectGetPropertyData(
                _AUDIO_OBJECT_SYSTEM,
                ctypes.byref(addr),
                0,
                None,
                ctypes.byref(size),
                devices,
            )
            != 0
        ):
            return False

        in_streams_addr = _AudioObjectPropertyAddress(
            _PROP_STREAMS, _SCOPE_INPUT, _ELEMENT_MAIN
        )
        running_addr = _AudioObjectPropertyAddress(
            _PROP_DEVICE_RUNNING_SOMEWHERE, _SCOPE_INPUT, _ELEMENT_MAIN
        )
        for dev_id in devices:
            stream_size = ctypes.c_uint32(0)
            if (
                ca.AudioObjectGetPropertyDataSize(
                    dev_id,
                    ctypes.byref(in_streams_addr),
                    0,
                    None,
                    ctypes.byref(stream_size),
                )
                != 0
            ):
                continue
            if stream_size.value == 0:
                continue  # output-only device
            running = ctypes.c_uint32(0)
            run_size = ctypes.c_uint32(ctypes.sizeof(running))
            if (
                ca.AudioObjectGetPropertyData(
                    dev_id,
                    ctypes.byref(running_addr),
                    0,
                    None,
                    ctypes.byref(run_size),
                    ctypes.byref(running),
                )
                == 0
                and running.value != 0
            ):
                return True
        return False
    except Exception as exc:
        log.debug("Microphone check failed: %s", exc)
        return False


# ---------- Focus / Do Not Disturb detection (best-effort) ----------
def parse_focus_assertions(raw: str) -> bool:
    """Return True if a DoNotDisturb ``Assertions.json`` payload has active records."""
    try:
        payload = json.loads(raw)
    except (ValueError, TypeError):
        return False
    if not isinstance(payload, dict):
        return False
    data = payload.get("data")
    if not isinstance(data, list):
        return False
    for entry in data:
        if not isinstance(entry, dict):
            continue
        records = entry.get("storeAssertionRecords")
        if isinstance(records, list) and len(records) > 0:
            return True
    return False


def is_focus_active(path: Path = FOCUS_ASSERTIONS_PATH) -> bool:
    """Best-effort check for macOS Focus / Do Not Disturb mode.

    Returns False gracefully if the file is missing or restricted by macOS privacy.
    """
    try:
        return parse_focus_assertions(path.read_text())
    except (OSError, PermissionError):
        return False


class PollingWatcher:
    """Lightweight daemon poller that reports boolean state transitions."""

    def __init__(
        self,
        check: Callable[[], bool],
        on_change: Callable[[bool], None],
        interval: float = 2.0,
    ):
        self._check = check
        self._on_change = on_change
        self._interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last: bool | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._last = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self._thread = None
        self._last = None

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                active = bool(self._check())
            except Exception:
                active = False
            if active != self._last:
                self._last = active
                try:
                    self._on_change(active)
                except Exception:
                    log.exception("Error in context auto-mute callback")
            self._stop.wait(self._interval)
