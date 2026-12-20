"""Focused AppKit NSPanel for recording a global hotkey (no Accessibility permission needed)."""

from __future__ import annotations

import logging
from collections.abc import Callable

import objc
from AppKit import (
    NSAlert,
    NSAlertStyleWarning,
    NSApp,
    NSApplicationActivateAllWindows,
    NSApplicationActivateIgnoringOtherApps,
    NSApplicationActivationPolicyAccessory,
    NSApplicationActivationPolicyRegular,
    NSBackingStoreBuffered,
    NSBezelStyleRounded,
    NSButton,
    NSColor,
    NSEvent,
    NSEventMaskKeyDown,
    NSFloatingWindowLevel,
    NSFont,
    NSMakeRect,
    NSPanel,
    NSRunningApplication,
    NSTextAlignmentCenter,
    NSTextField,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskTitled,
)
from Foundation import NSObject
from PyObjCTools import AppHelper

from ..controllers.hotkeys import (
    combo_from_nsevent_flags,
    format_hotkey,
    nsflags_to_carbon_modifiers,
)

_ESC_KEYCODE = 0x35
_DELETE_KEYCODES = {0x33, 0x75}  # Backspace, Forward Delete

log = logging.getLogger(__name__)
_active_recorder: _HotkeyRecorder | None = None


def _activate_app() -> None:
    if hasattr(NSApp, "activate"):
        NSApp.activate()
    else:
        NSApp.activateIgnoringOtherApps_(True)
    NSRunningApplication.currentApplication().activateWithOptions_(
        NSApplicationActivateAllWindows | NSApplicationActivateIgnoringOtherApps
    )


def _make_label(
    text: str,
    frame: tuple[float, float, float, float],
    size: float = 13.0,
    bold: bool = False,
    color=None,
):
    field = NSTextField.alloc().initWithFrame_(NSMakeRect(*frame))
    field.setStringValue_(text)
    field.setBezeled_(False)
    field.setDrawsBackground_(False)
    field.setEditable_(False)
    field.setSelectable_(False)
    field.setAlignment_(NSTextAlignmentCenter)
    field.setFont_(
        NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size)
    )
    if color is not None:
        field.setTextColor_(color)
    return field


class _PanelDelegate(NSObject):
    def initWithCallback_(self, on_close):
        obj = objc.super(_PanelDelegate, self).init()
        if obj is None:
            return None
        obj._on_close = on_close
        return obj

    def windowWillClose_(self, _notification):
        if self._on_close is not None:
            self._on_close()


class _ButtonTarget(NSObject):
    def initWithCallback_(self, callback):
        obj = objc.super(_ButtonTarget, self).init()
        if obj is None:
            return None
        obj._callback = callback
        return obj

    def invoke_(self, _sender):
        if self._callback is not None:
            self._callback()


class _RecorderPanel(NSPanel):
    _key_handler = None
    _cancel_handler = None

    def canBecomeKeyWindow(self):
        return True

    def canBecomeMainWindow(self):
        return True

    def acceptsFirstResponder(self):
        return True

    def keyDown_(self, event):
        if self._key_handler is not None:
            self._key_handler(event)

    def performKeyEquivalent_(self, event):
        if self._key_handler is not None:
            self._key_handler(event)
            return True
        return objc.super(_RecorderPanel, self).performKeyEquivalent_(event)

    def cancelOperation_(self, _sender):
        if self._cancel_handler is not None:
            self._cancel_handler()


class _HotkeyRecorder:
    def __init__(
        self,
        action_label: str,
        current_combo: str,
        on_result: Callable[[str, str | None], None],
    ):
        self._on_result = on_result
        self._finished = False
        self._monitor = None
        self._prev_policy = NSApp.activationPolicy()

        style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
        self._panel = (
            _RecorderPanel.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(0, 0, 360, 176),
                style,
                NSBackingStoreBuffered,
                False,
            )
        )
        self._panel.setTitle_(f"Set Hotkey — {action_label}")
        self._panel.setLevel_(NSFloatingWindowLevel)
        self._panel.setHidesOnDeactivate_(False)
        self._panel.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
        )
        self._panel.setReleasedWhenClosed_(False)
        self._panel._key_handler = self._handle_key_event
        self._panel._cancel_handler = self._handle_window_close

        content = self._panel.contentView()
        content.addSubview_(
            _make_label(
                f"Press a new shortcut for {action_label}",
                (20, 132, 320, 24),
                size=14.0,
                bold=True,
            )
        )
        current_display = format_hotkey(current_combo) or "None"
        content.addSubview_(
            _make_label(
                f"Current: {current_display}",
                (20, 104, 320, 20),
                size=12.0,
                color=NSColor.secondaryLabelColor(),
            )
        )
        self._status = _make_label(
            "Waiting for key press…",
            (20, 72, 320, 22),
            size=12.5,
            color=NSColor.controlAccentColor(),
        )
        content.addSubview_(self._status)
        content.addSubview_(
            _make_label(
                "Esc to cancel  ·  Delete to clear",
                (20, 48, 320, 18),
                size=11.0,
                color=NSColor.tertiaryLabelColor(),
            )
        )

        self._clear_target = _ButtonTarget.alloc().initWithCallback_(
            lambda: self._finish("clear", "")
        )
        self._cancel_target = _ButtonTarget.alloc().initWithCallback_(
            lambda: self._finish("cancel", None)
        )

        clear_btn = NSButton.alloc().initWithFrame_(NSMakeRect(86, 12, 90, 28))
        clear_btn.setTitle_("Clear")
        clear_btn.setBezelStyle_(NSBezelStyleRounded)
        clear_btn.setTarget_(self._clear_target)
        clear_btn.setAction_("invoke:")
        content.addSubview_(clear_btn)

        cancel_btn = NSButton.alloc().initWithFrame_(NSMakeRect(184, 12, 90, 28))
        cancel_btn.setTitle_("Cancel")
        cancel_btn.setBezelStyle_(NSBezelStyleRounded)
        cancel_btn.setTarget_(self._cancel_target)
        cancel_btn.setAction_("invoke:")
        content.addSubview_(cancel_btn)

        self._delegate = _PanelDelegate.alloc().initWithCallback_(
            self._handle_window_close
        )
        self._panel.setDelegate_(self._delegate)

    def open(self) -> None:
        log.info("Opening hotkey recorder panel (prev_policy=%s)", self._prev_policy)
        # Temporarily promote from Accessory -> Regular so macOS grants keyboard focus.
        if self._prev_policy != NSApplicationActivationPolicyRegular:
            NSApp.setActivationPolicy_(NSApplicationActivationPolicyRegular)
        self._monitor = NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
            NSEventMaskKeyDown, self._handle_monitor_event
        )
        self._panel.center()
        _activate_app()
        self._panel.orderFrontRegardless()
        self._panel.makeKeyAndOrderFront_(None)
        self._panel.makeFirstResponder_(self._panel)
        AppHelper.callAfter(self._log_focus_state)

    def _log_focus_state(self) -> None:
        if self._finished:
            return
        log.info(
            "Recorder focus state: app_active=%s visible=%s key=%s policy=%s",
            NSRunningApplication.currentApplication().isActive(),
            self._panel.isVisible(),
            self._panel.isKeyWindow(),
            NSApp.activationPolicy(),
        )

    def _handle_monitor_event(self, event):
        self._handle_key_event(event)

    def _finish(self, action: str, combo: str | None) -> None:
        global _active_recorder
        if self._finished:
            return
        self._finished = True
        log.info("Hotkey recorder finished: action=%s combo=%r", action, combo)

        if self._monitor is not None:
            NSEvent.removeMonitor_(self._monitor)
            self._monitor = None

        self._panel._key_handler = None
        self._panel._cancel_handler = None
        self._panel.setDelegate_(None)
        self._panel.orderOut_(None)
        if self._prev_policy != NSApp.activationPolicy():
            NSApp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        if _active_recorder is self:
            _active_recorder = None
        self._on_result(action, combo)

    def _handle_window_close(self) -> None:
        self._finish("cancel", None)

    def _handle_key_event(self, event) -> None:
        keycode = int(event.keyCode())
        flags = int(event.modifierFlags())
        carbon_mods = nsflags_to_carbon_modifiers(flags)
        log.info(
            "Recorder key event: keycode=%s carbon_mods=0x%x", keycode, carbon_mods
        )

        if keycode == _ESC_KEYCODE and carbon_mods == 0:
            self._finish("cancel", None)
            return

        if keycode in _DELETE_KEYCODES and carbon_mods == 0:
            self._finish("clear", "")
            return

        combo = combo_from_nsevent_flags(keycode, flags)
        if combo is None:
            self._status.setStringValue_("Include a modifier (⌃ ⌥ ⇧ ⌘) or use F1–F12")
            self._status.setTextColor_(NSColor.systemOrangeColor())
            return

        self._finish("set", combo)


def record_hotkey(
    action_label: str,
    current_combo: str,
    on_result: Callable[[str, str | None], None],
) -> None:
    """Open a focused recorder panel and call ``on_result(action, combo)``.

    ``action`` is one of ``"set"``, ``"clear"``, or ``"cancel"``.
    """
    global _active_recorder
    if _active_recorder is not None:
        _active_recorder._finish("cancel", None)
    recorder = _HotkeyRecorder(action_label, current_combo, on_result)
    _active_recorder = recorder
    # Open on the next run-loop turn so NSMenu finishes closing before we take focus.
    AppHelper.callAfter(recorder.open)


def show_warning_alert(title: str, message: str) -> None:
    """Display a simple modal warning alert (does not require Info.plist)."""
    _activate_app()
    alert = NSAlert.alloc().init()
    alert.setAlertStyle_(NSAlertStyleWarning)
    alert.setMessageText_(title)
    alert.setInformativeText_(message)
    alert.addButtonWithTitle_("OK")
    alert.runModal()
