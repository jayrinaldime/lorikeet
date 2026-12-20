"""Native AppKit Settings window for Kokoro Voice."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import objc
from AppKit import (
    NSApp,
    NSApplicationActivationPolicyAccessory,
    NSApplicationActivationPolicyRegular,
    NSBackingStoreBuffered,
    NSBezelStyleRounded,
    NSBox,
    NSBoxSeparator,
    NSButton,
    NSButtonTypePushOnPushOff,
    NSButtonTypeSwitch,
    NSColor,
    NSFont,
    NSImage,
    NSImageOnly,
    NSMakeRect,
    NSMenuItem,
    NSPopUpButton,
    NSSegmentedControl,
    NSSlider,
    NSTabView,
    NSTabViewItem,
    NSTextAlignmentLeft,
    NSTextAlignmentRight,
    NSTextField,
    NSView,
    NSWindow,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskMiniaturizable,
    NSWindowStyleMaskTitled,
)
from Foundation import NSObject
from PyObjCTools import AppHelper

from .hotkey_recorder import _activate_app, _ButtonTarget, _PanelDelegate
from .hotkeys import format_hotkey

log = logging.getLogger(__name__)

_active_window: SettingsWindow | None = None

_WIN_WIDTH = 510
_WIN_HEIGHT = 440
_TAB_W = 460
_TAB_H = 360


class _ValueTarget(NSObject):
    """Objective-C target that forwards ``sender`` to a Python callback."""

    def initWithCallback_(self, callback):
        obj = objc.super(_ValueTarget, self).init()
        if obj is None:
            return None
        obj._callback = callback
        return obj

    def invoke_(self, sender):
        if self._callback is not None:
            self._callback(sender)


def _label(
    text: str,
    frame: tuple[float, float, float, float],
    size: float = 13.0,
    bold: bool = False,
    color=None,
    align=NSTextAlignmentLeft,
    wraps: bool = False,
):
    field = NSTextField.alloc().initWithFrame_(NSMakeRect(*frame))
    field.setStringValue_(text)
    field.setBezeled_(False)
    field.setDrawsBackground_(False)
    field.setEditable_(False)
    field.setSelectable_(False)
    field.setAlignment_(align)
    field.setFont_(
        NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size)
    )
    if color is not None:
        field.setTextColor_(color)
    if wraps:
        field.setUsesSingleLineMode_(False)
        field.setLineBreakMode_(0)  # NSLineBreakByWordWrapping
    return field


def _separator(frame: tuple[float, float, float, float]):
    box = NSBox.alloc().initWithFrame_(NSMakeRect(*frame))
    box.setBoxType_(NSBoxSeparator)
    return box


def _sf_symbol(name: str):
    img = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, name)
    if img:
        img.setTemplate_(True)
    return img


def flatten_voice_groups(groups: dict[str, list[str]]) -> list[tuple[str | None, str]]:
    """Flatten ``{group: [voice, ...]}`` into ``(voice_or_none, display_title)`` entries.

    Header entries use ``None`` as the voice identifier so UI popups can render
    disabled section dividers without duplicating logic.
    """
    entries: list[tuple[str | None, str]] = []
    for group, names in groups.items():
        if not names:
            continue
        entries.append((None, str(group)))
        for name in names:
            entries.append((name, f"  {name}"))
    return entries


def format_speed_label(speed: float) -> str:
    """Format a playback speed value like ``1×`` or ``1.25×``."""
    return f"{float(speed):g}×"


def format_auto_mute_status(reasons: list[str] | None) -> str:
    """Format the live auto-mute status line for the Auto-mute tab."""
    if not reasons:
        return "Not currently auto-muted."
    return f"Currently auto-muted ({', '.join(reasons)})."


class SettingsWindow:
    """Tabbed native AppKit window for configuring Kokoro Voice."""

    def __init__(
        self,
        *,
        modes: dict[str, str],
        speeds: list[float],
        min_speed: float,
        max_speed: float,
        icon_choices: dict[str, str],
        hotkey_labels: dict[str, str],
        auto_mute_labels: dict[str, str],
        get_state: Callable[[], dict[str, Any]],
        on_set_mode: Callable[[str], None],
        on_set_voice: Callable[[str], None],
        on_preview_voice: Callable[[], None],
        on_set_speed: Callable[[float], None],
        on_set_icon: Callable[[str], None],
        on_set_selection_interrupt: Callable[[bool], None],
        on_edit_hotkey: Callable[[str], None],
        on_clear_hotkey: Callable[[str], None],
        on_reset_hotkeys: Callable[[], None],
        on_set_auto_mute: Callable[[str, bool], None],
        on_close: Callable[[], None] | None = None,
    ):
        self._modes = modes
        self._mode_keys = list(modes.keys())
        self._speeds = speeds
        self._min_speed = min_speed
        self._max_speed = max_speed
        self._icon_choices = icon_choices
        self._icon_label_by_symbol = {sym: lbl for lbl, sym in icon_choices.items()}
        self._hotkey_labels = hotkey_labels
        self._auto_mute_labels = auto_mute_labels
        self._get_state = get_state
        self._on_set_mode = on_set_mode
        self._on_set_voice = on_set_voice
        self._on_preview_voice = on_preview_voice
        self._on_set_speed = on_set_speed
        self._on_set_icon = on_set_icon
        self._on_set_selection_interrupt = on_set_selection_interrupt
        self._on_edit_hotkey = on_edit_hotkey
        self._on_clear_hotkey = on_clear_hotkey
        self._on_reset_hotkeys = on_reset_hotkeys
        self._on_set_auto_mute = on_set_auto_mute
        self._on_close = on_close

        self._targets: list[Any] = []
        self._closed = False
        self._prev_policy = NSApp.activationPolicy()
        self._voice_sig: tuple[tuple[str, tuple[str, ...]], ...] | None = None

        style = (
            NSWindowStyleMaskTitled
            | NSWindowStyleMaskClosable
            | NSWindowStyleMaskMiniaturizable
        )
        self._window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, _WIN_WIDTH, _WIN_HEIGHT),
            style,
            NSBackingStoreBuffered,
            False,
        )
        self._window.setTitle_("Kokoro Voice Settings")
        self._window.setReleasedWhenClosed_(False)

        tab_view = NSTabView.alloc().initWithFrame_(
            NSMakeRect(14, 14, _WIN_WIDTH - 28, _WIN_HEIGHT - 28)
        )
        tab_view.addTabViewItem_(
            self._make_tab("general", "General", self._build_general())
        )
        tab_view.addTabViewItem_(
            self._make_tab("hotkeys", "Hotkeys", self._build_hotkeys())
        )
        tab_view.addTabViewItem_(
            self._make_tab("auto_mute", "Auto-mute", self._build_auto_mute())
        )
        self._window.contentView().addSubview_(tab_view)

        self._delegate = _PanelDelegate.alloc().initWithCallback_(self._handle_close)
        self._window.setDelegate_(self._delegate)

        self.refresh()

    def _keep_button_target(self, btn, callback):
        target = _ButtonTarget.alloc().initWithCallback_(callback)
        self._targets.append(target)
        btn.setTarget_(target)
        btn.setAction_("invoke:")
        return btn

    def _keep_value_target(self, ctrl, callback):
        target = _ValueTarget.alloc().initWithCallback_(callback)
        self._targets.append(target)
        ctrl.setTarget_(target)
        ctrl.setAction_("invoke:")
        return ctrl

    def _make_tab(self, identifier: str, label: str, view: NSView) -> NSTabViewItem:
        item = NSTabViewItem.alloc().initWithIdentifier_(identifier)
        item.setLabel_(label)
        item.setView_(view)
        return item

    def _build_general(self) -> NSView:
        view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, _TAB_W, _TAB_H))

        # What to speak
        view.addSubview_(_label("What to speak", (20, 318, 120, 22), bold=True))
        seg = NSSegmentedControl.alloc().initWithFrame_(NSMakeRect(150, 315, 290, 26))
        seg.setSegmentCount_(len(self._mode_keys))
        seg_width = 290.0 / max(1, len(self._mode_keys))
        for idx, key in enumerate(self._mode_keys):
            seg.setLabel_forSegment_(self._modes[key], idx)
            seg.setWidth_forSegment_(seg_width, idx)
        self._keep_value_target(seg, self._handle_mode_changed)
        self._mode_seg = seg
        view.addSubview_(seg)

        # Voice
        view.addSubview_(_label("Voice", (20, 272, 120, 22), bold=True))
        popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
            NSMakeRect(150, 268, 210, 26), False
        )
        popup.setAutoenablesItems_(False)
        self._keep_value_target(popup, self._handle_voice_changed)
        self._voice_popup = popup
        view.addSubview_(popup)

        preview_btn = NSButton.alloc().initWithFrame_(NSMakeRect(368, 268, 72, 26))
        preview_btn.setTitle_("Preview")
        preview_btn.setBezelStyle_(NSBezelStyleRounded)
        self._keep_button_target(preview_btn, self._on_preview_voice)
        view.addSubview_(preview_btn)

        # Speed
        view.addSubview_(_label("Speed", (20, 224, 120, 22), bold=True))
        slider = NSSlider.alloc().initWithFrame_(NSMakeRect(150, 224, 225, 22))
        slider.setMinValue_(self._min_speed)
        slider.setMaxValue_(self._max_speed)
        slider.setContinuous_(False)
        self._keep_value_target(slider, self._handle_speed_slider)
        self._speed_slider = slider
        view.addSubview_(slider)

        self._speed_label = _label(
            "1×", (382, 224, 58, 22), size=13.0, bold=True, align=NSTextAlignmentRight
        )
        view.addSubview_(self._speed_label)

        self._speed_buttons: dict[float, NSButton] = {}
        btn_w = 54
        gap = 5
        for idx, sp in enumerate(self._speeds):
            x = 150 + idx * (btn_w + gap)
            btn = NSButton.alloc().initWithFrame_(NSMakeRect(x, 188, btn_w, 26))
            btn.setTitle_(format_speed_label(sp))
            btn.setBezelStyle_(NSBezelStyleRounded)
            btn.setButtonType_(NSButtonTypePushOnPushOff)
            self._keep_button_target(btn, lambda s=sp: self._on_set_speed(s))
            self._speed_buttons[sp] = btn
            view.addSubview_(btn)

        view.addSubview_(_separator((20, 172, 420, 1)))

        # Menu bar icon
        view.addSubview_(_label("Menu bar icon", (20, 134, 120, 22), bold=True))
        self._icon_buttons: dict[str, NSButton] = {}
        cols = 5
        icon_w = 54
        icon_h = 40
        icon_gap_x = 5
        icon_gap_y = 6
        for idx, (label, sym_name) in enumerate(self._icon_choices.items()):
            row = idx // cols
            col = idx % cols
            x = 150 + col * (icon_w + icon_gap_x)
            y = 114 - row * (icon_h + icon_gap_y)
            btn = NSButton.alloc().initWithFrame_(NSMakeRect(x, y, icon_w, icon_h))
            btn.setBezelStyle_(NSBezelStyleRounded)
            btn.setButtonType_(NSButtonTypePushOnPushOff)
            img = _sf_symbol(sym_name)
            if img is not None:
                btn.setImage_(img)
                btn.setImagePosition_(NSImageOnly)
            else:
                btn.setTitle_(label[:3])
            btn.setToolTip_(label)
            self._keep_button_target(btn, lambda s=sym_name: self._on_set_icon(s))
            self._icon_buttons[sym_name] = btn
            view.addSubview_(btn)

        self._icon_caption = _label(
            "",
            (150, 44, 290, 18),
            size=11.5,
            color=NSColor.secondaryLabelColor(),
        )
        view.addSubview_(self._icon_caption)

        # Playback interrupt toggle
        interrupt_cb = NSButton.alloc().initWithFrame_(NSMakeRect(20, 14, 420, 22))
        interrupt_cb.setButtonType_(NSButtonTypeSwitch)
        interrupt_cb.setTitle_(
            "Interrupt playback when speaking selection or clipboard"
        )
        self._keep_value_target(interrupt_cb, self._handle_interrupt_toggled)
        self._interrupt_cb = interrupt_cb
        view.addSubview_(interrupt_cb)

        return view

    def _build_hotkeys(self) -> NSView:
        view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, _TAB_W, _TAB_H))

        view.addSubview_(
            _label(
                "Click a shortcut button and press the keys you want to use. "
                "Press Esc to cancel or Delete to clear.",
                (20, 306, 420, 36),
                size=12.0,
                color=NSColor.secondaryLabelColor(),
                wraps=True,
            )
        )

        self._hotkey_buttons: dict[str, NSButton] = {}
        y = 262
        for name, label in self._hotkey_labels.items():
            view.addSubview_(_label(label, (20, y, 186, 24), size=13.0))

            btn = NSButton.alloc().initWithFrame_(NSMakeRect(212, y - 2, 148, 28))
            btn.setBezelStyle_(NSBezelStyleRounded)
            btn.setTitle_("None")
            self._keep_button_target(btn, lambda n=name: self._on_edit_hotkey(n))
            self._hotkey_buttons[name] = btn
            view.addSubview_(btn)

            clear_btn = NSButton.alloc().initWithFrame_(NSMakeRect(368, y - 2, 72, 28))
            clear_btn.setBezelStyle_(NSBezelStyleRounded)
            clear_btn.setTitle_("Clear")
            self._keep_button_target(clear_btn, lambda n=name: self._on_clear_hotkey(n))
            view.addSubview_(clear_btn)

            y -= 42

        view.addSubview_(_separator((20, 68, 420, 1)))

        reset_btn = NSButton.alloc().initWithFrame_(NSMakeRect(20, 22, 150, 28))
        reset_btn.setBezelStyle_(NSBezelStyleRounded)
        reset_btn.setTitle_("Reset to defaults")
        self._keep_button_target(reset_btn, self._on_reset_hotkeys)
        view.addSubview_(reset_btn)

        view.addSubview_(
            _label(
                "Changes take effect immediately.",
                (180, 25, 260, 20),
                size=11.5,
                color=NSColor.tertiaryLabelColor(),
                align=NSTextAlignmentRight,
            )
        )

        return view

    def _build_auto_mute(self) -> NSView:
        view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, _TAB_W, _TAB_H))

        view.addSubview_(
            _label(
                "Automatically mute Kokoro when these conditions are active. "
                "Manual mute is never cleared by auto-mute.",
                (20, 306, 420, 36),
                size=12.0,
                color=NSColor.secondaryLabelColor(),
                wraps=True,
            )
        )

        descriptions = {
            "screen_lock": "Mute while your Mac screen is locked.",
            "mic": "Mute while an app is actively using your microphone.",
            "focus": "Mute while a macOS Focus mode is enabled.",
        }

        self._auto_mute_checkboxes: dict[str, NSButton] = {}
        y = 260
        for key, label in self._auto_mute_labels.items():
            cb = NSButton.alloc().initWithFrame_(NSMakeRect(20, y, 420, 22))
            cb.setButtonType_(NSButtonTypeSwitch)
            cb.setTitle_(label)
            self._keep_value_target(
                cb, lambda sender, k=key: self._handle_auto_mute_toggled(k, sender)
            )
            self._auto_mute_checkboxes[key] = cb
            view.addSubview_(cb)

            desc = descriptions.get(key, "")
            if desc:
                view.addSubview_(
                    _label(
                        desc,
                        (40, y - 20, 400, 18),
                        size=11.5,
                        color=NSColor.secondaryLabelColor(),
                    )
                )
            y -= 58

        view.addSubview_(_separator((20, 82, 420, 1)))
        self._auto_mute_status = _label(
            "Not currently auto-muted.",
            (20, 44, 420, 22),
            size=12.0,
            color=NSColor.secondaryLabelColor(),
        )
        view.addSubview_(self._auto_mute_status)

        return view

    def _populate_voices(self, groups: dict[str, list[str]], selected: str) -> None:
        sig = tuple((str(g), tuple(names)) for g, names in groups.items())
        if sig != self._voice_sig:
            self._voice_sig = sig
            self._voice_popup.removeAllItems()
            menu = self._voice_popup.menu()
            for voice_id, title in flatten_voice_groups(groups):
                item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                    title, None, ""
                )
                if voice_id is None:
                    item.setEnabled_(False)
                else:
                    item.setRepresentedObject_(voice_id)
                menu.addItem_(item)

        if not selected:
            return
        for idx in range(self._voice_popup.numberOfItems()):
            item = self._voice_popup.itemAtIndex_(idx)
            if item.representedObject() == selected:
                self._voice_popup.selectItemAtIndex_(idx)
                break

    def refresh(self) -> None:
        """Sync all controls from the latest state dict returned by ``get_state``."""
        if self._closed:
            return
        state = self._get_state()

        mode = state.get("mode", "summary")
        if mode in self._mode_keys:
            self._mode_seg.setSelectedSegment_(self._mode_keys.index(mode))

        voices = state.get("voices") or {}
        if voices:
            self._populate_voices(voices, state.get("voice", ""))

        speed = float(state.get("speed", 1.0))
        self._speed_slider.setDoubleValue_(speed)
        self._speed_label.setStringValue_(format_speed_label(speed))
        for sp, btn in self._speed_buttons.items():
            btn.setState_(1 if abs(speed - sp) < 0.01 else 0)

        icon_name = state.get("icon_name", "")
        for sym_name, btn in self._icon_buttons.items():
            btn.setState_(1 if sym_name == icon_name else 0)
        icon_label = self._icon_label_by_symbol.get(icon_name, icon_name)
        self._icon_caption.setStringValue_(
            f"Selected: {icon_label}" if icon_label else ""
        )

        self._interrupt_cb.setState_(1 if state.get("selection_interrupt", True) else 0)

        active_hotkeys = state.get("hotkeys") or {}
        for name, btn in self._hotkey_buttons.items():
            hint = format_hotkey(active_hotkeys.get(name, ""))
            btn.setTitle_(hint or "None")

        auto_prefs = state.get("auto_mute_prefs") or {}
        for key, cb in self._auto_mute_checkboxes.items():
            cb.setState_(1 if auto_prefs.get(key, False) else 0)

        self._auto_mute_status.setStringValue_(
            format_auto_mute_status(state.get("auto_muted_reasons"))
        )

    def _handle_mode_changed(self, sender) -> None:
        idx = int(sender.selectedSegment())
        if 0 <= idx < len(self._mode_keys):
            self._on_set_mode(self._mode_keys[idx])

    def _handle_voice_changed(self, sender) -> None:
        item = sender.selectedItem()
        if item is None:
            return
        voice_id = item.representedObject()
        if voice_id:
            self._on_set_voice(str(voice_id))

    def _handle_speed_slider(self, sender) -> None:
        raw = float(sender.doubleValue())
        snapped = round(raw * 20.0) / 20.0
        self._speed_label.setStringValue_(format_speed_label(snapped))
        self._on_set_speed(snapped)

    def _handle_interrupt_toggled(self, sender) -> None:
        self._on_set_selection_interrupt(bool(sender.state()))

    def _handle_auto_mute_toggled(self, key: str, sender) -> None:
        self._on_set_auto_mute(key, bool(sender.state()))

    def show(self) -> None:
        if self._prev_policy != NSApplicationActivationPolicyRegular:
            NSApp.setActivationPolicy_(NSApplicationActivationPolicyRegular)
        self._window.center()
        _activate_app()
        self._window.makeKeyAndOrderFront_(None)

    def focus(self) -> None:
        self.refresh()
        _activate_app()
        self._window.makeKeyAndOrderFront_(None)

    def close(self) -> None:
        if self._closed:
            return
        self._window.performClose_(None)

    def _handle_close(self) -> None:
        global _active_window
        if self._closed:
            return
        self._closed = True
        self._window.setDelegate_(None)
        if self._prev_policy != NSApp.activationPolicy():
            NSApp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        if _active_window is self:
            _active_window = None
        if self._on_close is not None:
            self._on_close()


def open_settings_window(**kwargs) -> SettingsWindow:
    """Open the singleton Settings window (or bring it to the front if already open)."""
    global _active_window
    if _active_window is not None and not _active_window._closed:
        _active_window.focus()
        return _active_window
    win = SettingsWindow(**kwargs)
    _active_window = win
    AppHelper.callAfter(win.show)
    return win


def refresh_settings_window() -> None:
    """Refresh the open Settings window if one exists."""
    if _active_window is not None and not _active_window._closed:
        _active_window.refresh()
