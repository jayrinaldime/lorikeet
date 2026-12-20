"""Capture currently selected text in any macOS app via synthetic Cmd+C."""

from __future__ import annotations

import ctypes
import logging
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

_APP_SERVICES_FRAMEWORK = (
    "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
)
_KEY_CODE_C = 0x08  # ANSI US virtual key code for 'c'
_CG_EVENT_FLAG_MASK_COMMAND = 0x00100000
_CG_HID_EVENT_TAP = 0

ACCESSIBILITY_INSTRUCTIONS = (
    "Accessibility permission is required to capture selected text. "
    "Open System Settings -> Privacy & Security -> Device Control and Data Access "
    "(or Accessibility on older macOS) and enable KokoroVoice. "
    "If you recently rebuilt or re-signed the app, remove the old entry with '-' "
    "and re-add /Applications/KokoroVoice.app with '+'."
)

_app_services_cache: ctypes.CDLL | None = None


def _load_app_services() -> ctypes.CDLL:
    global _app_services_cache
    if _app_services_cache is not None:
        return _app_services_cache
    lib = ctypes.CDLL(_APP_SERVICES_FRAMEWORK)
    lib.AXIsProcessTrusted.argtypes = []
    lib.AXIsProcessTrusted.restype = ctypes.c_bool

    lib.CGEventCreateKeyboardEvent.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint16,
        ctypes.c_bool,
    ]
    lib.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p

    lib.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    lib.CGEventSetFlags.restype = None

    lib.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    lib.CGEventPost.restype = None

    lib.CFRelease.argtypes = [ctypes.c_void_p]
    lib.CFRelease.restype = None

    _app_services_cache = lib
    return lib


def is_accessibility_trusted() -> bool:
    """Return ``True`` if this process has macOS Accessibility permission."""
    try:
        return bool(_load_app_services().AXIsProcessTrusted())
    except (OSError, AttributeError) as exc:
        log.warning("Could not check Accessibility trust status: %s", exc)
        return False


def send_cmd_c() -> None:
    """Post a synthetic Cmd+C keypress to the frontmost macOS application."""
    lib = _load_app_services()
    key_down = lib.CGEventCreateKeyboardEvent(None, _KEY_CODE_C, True)
    key_up = lib.CGEventCreateKeyboardEvent(None, _KEY_CODE_C, False)
    try:
        if key_down:
            lib.CGEventSetFlags(key_down, _CG_EVENT_FLAG_MASK_COMMAND)
            lib.CGEventPost(_CG_HID_EVENT_TAP, key_down)
        if key_up:
            lib.CGEventSetFlags(key_up, _CG_EVENT_FLAG_MASK_COMMAND)
            lib.CGEventPost(_CG_HID_EVENT_TAP, key_up)
    finally:
        if key_down:
            lib.CFRelease(key_down)
        if key_up:
            lib.CFRelease(key_up)


class SystemPasteboard:
    """Thin wrapper around ``AppKit.NSPasteboard.generalPasteboard()``."""

    def __init__(self, pasteboard: Any | None = None):
        if pasteboard is None:
            from AppKit import NSPasteboard

            pasteboard = NSPasteboard.generalPasteboard()
        self._pb = pasteboard

    def change_count(self) -> int:
        return int(self._pb.changeCount())

    def get_string(self) -> str:
        from AppKit import NSPasteboardTypeString

        value = self._pb.stringForType_(NSPasteboardTypeString)
        return str(value) if value is not None else ""

    def snapshot(self) -> list[list[tuple[Any, bytes]]]:
        """Snapshot all pasteboard items and their UTI data payloads."""
        saved: list[list[tuple[Any, bytes]]] = []
        for item in self._pb.pasteboardItems() or []:
            entries: list[tuple[Any, bytes]] = []
            for uti in item.types() or []:
                data = item.dataForType_(uti)
                if data is not None:
                    entries.append((uti, bytes(data)))
            if entries:
                saved.append(entries)
        return saved

    def restore(self, snapshot: list[list[tuple[Any, bytes]]]) -> None:
        """Restore a previously captured pasteboard snapshot."""
        from AppKit import NSPasteboardItem
        from Foundation import NSData

        self._pb.clearContents()
        if not snapshot:
            return
        items = []
        for entries in snapshot:
            new_item = NSPasteboardItem.alloc().init()
            for uti, raw in entries:
                ns_data = NSData.dataWithBytes_length_(raw, len(raw))
                new_item.setData_forType_(ns_data, uti)
            items.append(new_item)
        self._pb.writeObjects_(items)


def capture_selected_text(
    pasteboard: Any | None = None,
    send_copy: Callable[[], None] | None = None,
    timeout: float = 0.2,
    poll_interval: float = 0.015,
    is_trusted: bool | Callable[[], bool] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> str:
    """Capture highlighted text from the frontmost app without clobbering the clipboard.

    Returns ``""`` silently when nothing is selected or Accessibility permission
    is missing. Always restores the previous clipboard if ``change_count`` changed.
    """
    if is_trusted is None:
        trusted = is_accessibility_trusted()
    elif callable(is_trusted):
        trusted = bool(is_trusted())
    else:
        trusted = bool(is_trusted)

    if not trusted:
        log.warning(ACCESSIBILITY_INSTRUCTIONS)
        return ""

    pb = SystemPasteboard() if pasteboard is None else pasteboard
    copy_fn = send_cmd_c if send_copy is None else send_copy

    saved = pb.snapshot()
    initial_count = pb.change_count()

    copy_fn()

    deadline = monotonic() + timeout
    changed = pb.change_count() != initial_count
    while not changed and monotonic() < deadline:
        sleep(poll_interval)
        changed = pb.change_count() != initial_count

    if not changed:
        return ""

    try:
        return pb.get_string() or ""
    finally:
        try:
            pb.restore(saved)
        except Exception:
            log.exception("Failed to restore clipboard after capturing selection")


def read_clipboard_text(pasteboard: Any | None = None) -> str:
    """Return current plain-text clipboard contents, or ``""`` if empty/non-text.

    Does not require macOS Accessibility permission.
    """
    pb = SystemPasteboard() if pasteboard is None else pasteboard
    try:
        text = pb.get_string()
    except Exception:
        log.exception("Failed to read plain text from clipboard")
        return ""
    return text if isinstance(text, str) else ""
