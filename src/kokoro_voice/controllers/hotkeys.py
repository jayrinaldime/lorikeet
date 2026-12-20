"""Global macOS hotkeys via Carbon RegisterEventHotKey (no Accessibility permission needed)."""

from __future__ import annotations

import ctypes
import json
import logging
import threading
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_PREFS_PATH = Path.home() / ".kokoro-tts" / "menubar.json"
DEFAULT_HOTKEYS: dict[str, str] = {
    "stop": "ctrl+opt+s",
    "mute": "ctrl+opt+m",
    "selection": "ctrl+opt+r",
    "clipboard": "ctrl+opt+v",
    "speed_up": "ctrl+opt+=",
    "speed_down": "ctrl+opt+-",
}

# Carbon modifier masks (HIToolbox/Events.h)
CMD_KEY = 0x0100
SHIFT_KEY = 0x0200
OPTION_KEY = 0x0800
CONTROL_KEY = 0x1000

# AppKit NSEventModifierFlags (AppKit/NSEvent.h)
NS_SHIFT_FLAG = 1 << 17
NS_CONTROL_FLAG = 1 << 18
NS_OPTION_FLAG = 1 << 19
NS_COMMAND_FLAG = 1 << 20

MODIFIER_ALIASES: dict[str, int] = {
    "cmd": CMD_KEY,
    "command": CMD_KEY,
    "super": CMD_KEY,
    "meta": CMD_KEY,
    "ctrl": CONTROL_KEY,
    "control": CONTROL_KEY,
    "opt": OPTION_KEY,
    "option": OPTION_KEY,
    "alt": OPTION_KEY,
    "shift": SHIFT_KEY,
}

# Standard macOS display order for modifier glyphs
MODIFIER_SYMBOLS: list[tuple[int, str]] = [
    (CONTROL_KEY, "⌃"),
    (OPTION_KEY, "⌥"),
    (SHIFT_KEY, "⇧"),
    (CMD_KEY, "⌘"),
]

# ANSI US virtual key codes (HIToolbox/Events.h)
KEY_CODES: dict[str, int] = {
    # Letters
    "a": 0x00,
    "s": 0x01,
    "d": 0x02,
    "f": 0x03,
    "h": 0x04,
    "g": 0x05,
    "z": 0x06,
    "x": 0x07,
    "c": 0x08,
    "v": 0x09,
    "b": 0x0B,
    "q": 0x0C,
    "w": 0x0D,
    "e": 0x0E,
    "r": 0x0F,
    "y": 0x10,
    "t": 0x11,
    "o": 0x1F,
    "u": 0x20,
    "i": 0x22,
    "p": 0x23,
    "l": 0x25,
    "j": 0x26,
    "k": 0x28,
    "n": 0x2D,
    "m": 0x2E,
    # Digits
    "1": 0x12,
    "2": 0x13,
    "3": 0x14,
    "4": 0x15,
    "6": 0x16,
    "5": 0x17,
    "9": 0x19,
    "7": 0x1A,
    "8": 0x1C,
    "0": 0x1D,
    # Punctuation
    "=": 0x18,
    "-": 0x1B,
    "]": 0x1E,
    "[": 0x21,
    "'": 0x27,
    ";": 0x29,
    "\\": 0x2A,
    ",": 0x2B,
    "/": 0x2C,
    ".": 0x2F,
    "`": 0x32,
    # Special keys
    "return": 0x24,
    "enter": 0x24,
    "tab": 0x30,
    "space": 0x31,
    "delete": 0x33,
    "backspace": 0x33,
    "escape": 0x35,
    "esc": 0x35,
    "forwarddelete": 0x75,
    "home": 0x73,
    "end": 0x77,
    "pageup": 0x74,
    "pagedown": 0x79,
    "left": 0x7B,
    "right": 0x7C,
    "down": 0x7D,
    "up": 0x7E,
    # Function keys
    "f1": 0x7A,
    "f2": 0x78,
    "f3": 0x63,
    "f4": 0x76,
    "f5": 0x60,
    "f6": 0x61,
    "f7": 0x62,
    "f8": 0x64,
    "f9": 0x65,
    "f10": 0x6D,
    "f11": 0x67,
    "f12": 0x6F,
}

FUNCTION_KEYS = {f"f{i}" for i in range(1, 13)}

# Reverse mapping: virtual key code -> canonical key name (first entry wins,
# so aliases like enter/backspace/esc do not override return/delete/escape).
KEY_CODE_NAMES: dict[int, str] = {}
for _name, _code in KEY_CODES.items():
    KEY_CODE_NAMES.setdefault(_code, _name)

# Canonical modifier output order for combo strings.
_MODIFIER_NAMES: list[tuple[int, str]] = [
    (CONTROL_KEY, "ctrl"),
    (OPTION_KEY, "opt"),
    (SHIFT_KEY, "shift"),
    (CMD_KEY, "cmd"),
]

KEY_LABELS: dict[str, str] = {
    "return": "↩",
    "enter": "↩",
    "tab": "⇥",
    "space": "Space",
    "delete": "⌫",
    "backspace": "⌫",
    "escape": "Esc",
    "esc": "Esc",
    "forwarddelete": "⌦",
    "home": "↖",
    "end": "↘",
    "pageup": "⇞",
    "pagedown": "⇟",
    "left": "←",
    "right": "→",
    "down": "↓",
    "up": "↑",
}

# Carbon event constants
_CARBON_FRAMEWORK = "/System/Library/Frameworks/Carbon.framework/Carbon"
_EVENT_CLASS_KEYBOARD = 0x6B657962  # 'keyb'
_EVENT_HOTKEY_PRESSED = 5
_EVENT_PARAM_DIRECT_OBJECT = 0x2D2D2D2D  # '----'
_TYPE_EVENT_HOTKEY_ID = 0x686B6964  # 'hkid'
_HOTKEY_SIGNATURE = 0x4B4F4B4F  # 'KOKO'
_NO_ERR = 0


def parse_hotkey(combo: str) -> tuple[int, int]:
    """Parse a shortcut string like ``"ctrl+opt+s"`` into ``(keycode, modifier_mask)``.

    Raises ``ValueError`` if the string is empty, malformed, has duplicate
    modifiers, multiple keys, an unknown modifier/key, or no modifier for a
    non-function key.
    """
    if not isinstance(combo, str):
        raise ValueError(f"Hotkey must be a string, got {type(combo).__name__}")  # noqa: TRY004
    raw = combo.strip()
    if not raw:
        raise ValueError("Hotkey string cannot be empty")

    parts = [p.strip().lower() for p in raw.split("+")]
    if any(not p for p in parts):
        raise ValueError(f"Malformed hotkey string: {combo!r}")

    modifier_mask = 0
    key_name: str | None = None

    for part in parts:
        if part in MODIFIER_ALIASES:
            bit = MODIFIER_ALIASES[part]
            if modifier_mask & bit:
                raise ValueError(f"Duplicate modifier {part!r} in hotkey {combo!r}")
            modifier_mask |= bit
        elif part in KEY_CODES:
            if key_name is not None:
                raise ValueError(
                    f"Multiple keys ({key_name!r}, {part!r}) in hotkey {combo!r}"
                )
            key_name = part
        else:
            raise ValueError(f"Unknown key or modifier {part!r} in hotkey {combo!r}")

    if key_name is None:
        raise ValueError(f"Hotkey {combo!r} is missing a key")

    if modifier_mask == 0 and key_name not in FUNCTION_KEYS:
        raise ValueError(f"Hotkey {combo!r} must include at least one modifier key")

    return KEY_CODES[key_name], modifier_mask


def nsflags_to_carbon_modifiers(flags: int) -> int:
    """Convert AppKit ``NSEventModifierFlags`` into a Carbon modifier mask."""
    mods = 0
    if flags & NS_CONTROL_FLAG:
        mods |= CONTROL_KEY
    if flags & NS_OPTION_FLAG:
        mods |= OPTION_KEY
    if flags & NS_SHIFT_FLAG:
        mods |= SHIFT_KEY
    if flags & NS_COMMAND_FLAG:
        mods |= CMD_KEY
    return mods


def combo_from_keycode(keycode: int, carbon_modifiers: int) -> str | None:
    """Convert ``(keycode, carbon_modifiers)`` into a canonical shortcut string.

    Returns ``None`` for unknown keycodes or unmodified non-function keys.
    """
    key_name = KEY_CODE_NAMES.get(keycode)
    if key_name is None:
        return None
    mods = [label for bit, label in _MODIFIER_NAMES if carbon_modifiers & bit]
    if not mods and key_name not in FUNCTION_KEYS:
        return None
    return "+".join([*mods, key_name])


def combo_from_nsevent_flags(keycode: int, modifier_flags: int) -> str | None:
    """Convert an AppKit ``NSEvent`` ``(keyCode, modifierFlags)`` pair into a combo string."""
    return combo_from_keycode(keycode, nsflags_to_carbon_modifiers(modifier_flags))


def format_hotkey(combo: str) -> str:
    """Format a valid hotkey string as macOS glyphs, e.g. ``"ctrl+opt+s"`` -> ``"⌃⌥S"``.

    Returns an empty string if ``combo`` is empty or invalid.
    """
    try:
        _, modifier_mask = parse_hotkey(combo)
    except ValueError:
        return ""
    key_part = [p.strip().lower() for p in combo.split("+")][-1]
    for token in (p.strip().lower() for p in combo.split("+")):
        if token in KEY_CODES:
            key_part = token
            break
    mods = "".join(sym for bit, sym in MODIFIER_SYMBOLS if modifier_mask & bit)
    label = KEY_LABELS.get(key_part, key_part.upper())
    return f"{mods}{label}"


def load_hotkeys(path: Path = DEFAULT_PREFS_PATH) -> dict[str, str]:
    """Load hotkey bindings from ``menubar.json``, falling back to ``DEFAULT_HOTKEYS``.

    Missing files, invalid JSON, or missing ``hotkeys`` key all fall back cleanly.
    Explicitly setting a binding to ``""`` or ``None`` disables it.
    """
    result = dict(DEFAULT_HOTKEYS)
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return result
    if not isinstance(data, dict):
        return result
    configured = data.get("hotkeys")
    if not isinstance(configured, dict):
        return result
    for name, value in configured.items():
        if not isinstance(name, str):
            continue
        if value is None:
            result[name] = ""
        elif isinstance(value, str):
            result[name] = value
    return result


def save_hotkey(name: str, combo: str, path: Path = DEFAULT_PREFS_PATH) -> None:
    """Persist a single hotkey binding in ``menubar.json``, preserving other keys."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            data = {}
    except (OSError, json.JSONDecodeError):
        data = {}
    hotkeys = data.get("hotkeys")
    if not isinstance(hotkeys, dict):
        hotkeys = dict(DEFAULT_HOTKEYS)
    hotkeys[name] = combo
    data["hotkeys"] = hotkeys
    path.write_text(json.dumps(data, indent=2))


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [
        ("eventClass", ctypes.c_uint32),
        ("eventKind", ctypes.c_uint32),
    ]


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [
        ("signature", ctypes.c_uint32),
        ("id", ctypes.c_uint32),
    ]


_EVENT_HANDLER_PROTO = ctypes.CFUNCTYPE(
    ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
)


def _load_carbon() -> ctypes.CDLL:
    carbon = ctypes.CDLL(_CARBON_FRAMEWORK)
    carbon.GetApplicationEventTarget.argtypes = []
    carbon.GetApplicationEventTarget.restype = ctypes.c_void_p

    carbon.InstallEventHandler.argtypes = [
        ctypes.c_void_p,
        _EVENT_HANDLER_PROTO,
        ctypes.c_uint32,
        ctypes.POINTER(_EventTypeSpec),
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    carbon.InstallEventHandler.restype = ctypes.c_int32

    carbon.RemoveEventHandler.argtypes = [ctypes.c_void_p]
    carbon.RemoveEventHandler.restype = ctypes.c_int32

    carbon.RegisterEventHotKey.argtypes = [
        ctypes.c_uint32,
        ctypes.c_uint32,
        _EventHotKeyID,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    carbon.RegisterEventHotKey.restype = ctypes.c_int32

    carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
    carbon.UnregisterEventHotKey.restype = ctypes.c_int32

    carbon.GetEventParameter.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_void_p,
    ]
    carbon.GetEventParameter.restype = ctypes.c_int32
    return carbon


class HotkeyManager:
    """Reusable registry for system-wide macOS hotkeys via Carbon."""

    def __init__(self, carbon: ctypes.CDLL | None = None, dispatch_async: bool = True):
        self._carbon = carbon
        self._dispatch_async = dispatch_async
        self._target: ctypes.c_void_p | None = None
        self._handler_ref: ctypes.c_void_p | None = None
        self._handler_proc: _EVENT_HANDLER_PROTO | None = None
        self._next_id = 1
        # name -> (hotkey_id, hotkey_ref)
        self._by_name: dict[str, tuple[int, ctypes.c_void_p]] = {}
        # hotkey_id -> (name, callback)
        self._callbacks: dict[int, tuple[str, Callable[[], None]]] = {}

    def _ensure_installed(self) -> bool:
        if self._handler_ref is not None:
            return True
        if self._carbon is None:
            try:
                self._carbon = _load_carbon()
            except OSError as exc:
                log.warning(
                    "Could not load Carbon framework for global hotkeys: %s", exc
                )
                return False

        target = self._carbon.GetApplicationEventTarget()
        if not target:
            log.warning("GetApplicationEventTarget returned NULL; hotkeys disabled")
            return False

        def _on_event(_next_handler, event_ref, _user_data) -> int:
            hk_id = _EventHotKeyID()
            status = self._carbon.GetEventParameter(
                event_ref,
                _EVENT_PARAM_DIRECT_OBJECT,
                _TYPE_EVENT_HOTKEY_ID,
                None,
                ctypes.sizeof(hk_id),
                None,
                ctypes.byref(hk_id),
            )
            if status != _NO_ERR or hk_id.signature != _HOTKEY_SIGNATURE:
                return -9874  # eventNotHandledErr
            entry = self._callbacks.get(hk_id.id)
            if entry is None:
                return -9874
            name, callback = entry
            log.info("Hotkey pressed: %s (id=%s)", name, hk_id.id)
            if self._dispatch_async:
                threading.Thread(
                    target=self._invoke, args=(name, callback), daemon=True
                ).start()
            else:
                self._invoke(name, callback)
            return _NO_ERR

        self._handler_proc = _EVENT_HANDLER_PROTO(_on_event)
        spec = _EventTypeSpec(_EVENT_CLASS_KEYBOARD, _EVENT_HOTKEY_PRESSED)
        handler_ref = ctypes.c_void_p()
        status = self._carbon.InstallEventHandler(
            target,
            self._handler_proc,
            1,
            ctypes.byref(spec),
            None,
            ctypes.byref(handler_ref),
        )
        if status != _NO_ERR:
            log.warning("InstallEventHandler failed with status %s", status)
            self._handler_proc = None
            return False

        self._target = target
        self._handler_ref = handler_ref
        return True

    @staticmethod
    def _invoke(name: str, callback: Callable[[], None]) -> None:
        try:
            callback()
        except Exception:
            log.exception("Unhandled error in hotkey callback %r", name)

    def register(self, name: str, combo: str, callback: Callable[[], None]) -> bool:
        """Register a global hotkey for ``name``. Returns ``True`` if registered."""
        if not combo or not combo.strip():
            self.unregister(name)
            return False

        try:
            keycode, modifiers = parse_hotkey(combo)
        except ValueError as exc:
            log.warning("Invalid hotkey for %r (%r): %s", name, combo, exc)
            return False

        if not self._ensure_installed():
            return False

        if name in self._by_name:
            self.unregister(name)

        hk_id_num = self._next_id
        self._next_id += 1
        hk_id = _EventHotKeyID(_HOTKEY_SIGNATURE, hk_id_num)
        hk_ref = ctypes.c_void_p()

        status = self._carbon.RegisterEventHotKey(
            keycode, modifiers, hk_id, self._target, 0, ctypes.byref(hk_ref)
        )
        if status != _NO_ERR:
            log.warning(
                "Could not register hotkey %r (%s): OSStatus %s (may conflict with another app)",
                name,
                combo,
                status,
            )
            return False

        self._by_name[name] = (hk_id_num, hk_ref)
        self._callbacks[hk_id_num] = (name, callback)
        log.info(
            "Registered hotkey %r (%s, keycode=%s, mods=0x%x)",
            name,
            combo,
            keycode,
            modifiers,
        )
        return True

    def unregister(self, name: str) -> None:
        """Unregister a single hotkey by ``name`` if present."""
        entry = self._by_name.pop(name, None)
        if entry is None:
            return
        hk_id_num, hk_ref = entry
        self._callbacks.pop(hk_id_num, None)
        if self._carbon is not None and hk_ref:
            self._carbon.UnregisterEventHotKey(hk_ref)

    def unregister_all(self) -> None:
        """Unregister all hotkeys and remove the Carbon event handler."""
        for name in list(self._by_name):
            self.unregister(name)
        if self._carbon is not None and self._handler_ref is not None:
            self._carbon.RemoveEventHandler(self._handler_ref)
            self._handler_ref = None
            self._handler_proc = None
            self._target = None
