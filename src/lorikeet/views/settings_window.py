"""Native AppKit Settings window for Lorikeet."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from pathlib import Path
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
    NSMakeRect,
    NSMenu,
    NSMenuItem,
    NSModalResponseOK,
    NSOpenPanel,
    NSPopUpButton,
    NSScrollView,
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

from ..controllers.hotkeys import format_hotkey
from .hotkey_recorder import _activate_app, _ButtonTarget, _PanelDelegate

log = logging.getLogger(__name__)

_active_window: SettingsWindow | None = None

_WIN_WIDTH = 540
_WIN_HEIGHT = 468
_TAB_W = 490
_TAB_H = 388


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


def _ensure_edit_menu() -> None:
    """Install a standard Edit menu so Cmd+C/V/X/A/Z work in NSTextFields."""
    main_menu = NSApp.mainMenu()
    if main_menu is None:
        main_menu = NSMenu.alloc().init()
        NSApp.setMainMenu_(main_menu)

    if main_menu.itemWithTitle_("Edit") is not None:
        return

    edit_menu_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
        "Edit", None, ""
    )
    edit_menu = NSMenu.alloc().initWithTitle_("Edit")
    for title, action, key in (
        ("Undo", "undo:", "z"),
        ("Redo", "redo:", "Z"),
        ("Cut", "cut:", "x"),
        ("Copy", "copy:", "c"),
        ("Paste", "paste:", "v"),
        ("Select All", "selectAll:", "a"),
    ):
        edit_menu.addItem_(
            NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
        )
    edit_menu_item.setSubmenu_(edit_menu)
    main_menu.addItem_(edit_menu_item)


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


def format_pronunciation_entry(word: str, say: str | None) -> str:
    """Format a custom dictionary row label like ``kubectl → cube c t l``."""
    return f"{word} → {say}" if say is not None else word


def format_project_path(path: str, max_len: int = 40) -> str:
    """Shorten a project path with ``~`` and middle-ellipsis for compact UI rows."""
    home = str(Path.home())
    display = path
    if path == home:
        display = "~"
    elif path.startswith(home + os.sep):
        display = "~" + path[len(home) :]
    if len(display) <= max_len:
        return display
    keep = max(4, (max_len - 1) // 2)
    return f"{display[:keep]}…{display[-(max_len - keep - 1) :]}"


def collect_project_rows(
    voice_projects: dict[str, str] | None,
    auto_project_voices: dict[str, str] | None,
    project_voice_auto: bool,
    default_voice: str,
) -> list[dict[str, Any]]:
    """Merge pinned and auto-assigned project voice maps into sorted UI rows."""
    manual = voice_projects if isinstance(voice_projects, dict) else {}
    auto = auto_project_voices if isinstance(auto_project_voices, dict) else {}
    all_paths = set(manual.keys()) | set(auto.keys())
    rows: list[dict[str, Any]] = []
    for path in all_paths:
        pinned = manual.get(path)
        auto_v = auto.get(path)
        effective = pinned or (auto_v if project_voice_auto else None) or default_voice
        name = os.path.basename(path.rstrip(os.sep)) or path
        rows.append(
            {
                "path": path,
                "name": name,
                "pinned_voice": pinned,
                "auto_voice": auto_v,
                "effective_voice": effective,
                "is_pinned": bool(pinned),
            }
        )
    rows.sort(key=lambda r: (r["name"].lower(), r["path"]))
    return rows


class _FlippedView(NSView):
    """Top-aligned NSView for scroll view document contents."""

    def isFlipped(self):
        return True


class SettingsWindow:
    """Tabbed native AppKit window for configuring Lorikeet."""

    def __init__(
        self,
        *,
        modes: dict[str, str],
        speeds: list[float],
        min_speed: float,
        max_speed: float,
        hotkey_labels: dict[str, str],
        auto_mute_labels: dict[str, str],
        get_state: Callable[[], dict[str, Any]],
        on_set_mode: Callable[[str], None],
        on_set_voice: Callable[[str], None],
        on_preview_voice: Callable[[], None],
        on_set_speed: Callable[[float], None],
        on_set_selection_interrupt: Callable[[bool], None],
        on_edit_hotkey: Callable[[str], None],
        on_clear_hotkey: Callable[[str], None],
        on_reset_hotkeys: Callable[[], None],
        on_set_auto_mute: Callable[[str, bool], None],
        cjk_modes: dict[str, str] | None = None,
        cjk_han_defaults: dict[str, str] | None = None,
        on_set_cjk_mode: Callable[[str], None] | None = None,
        on_set_cjk_han_default: Callable[[str], None] | None = None,
        on_install_ja_dict: Callable[[], None] | None = None,
        pronunciation_rule_labels: dict[str, str] | None = None,
        on_set_pronunciation_rule: Callable[[str, bool], None] | None = None,
        on_toggle_pronunciation: Callable[[str, bool], None] | None = None,
        on_upsert_pronunciation: Callable[[str, str], None] | None = None,
        on_remove_pronunciation: Callable[[str], None] | None = None,
        on_open_pronunciations_file: Callable[[], None] | None = None,
        on_preview_text: Callable[[str], None] | None = None,
        on_copy_token: Callable[[], None] | None = None,
        on_rotate_token: Callable[[], None] | None = None,
        on_reveal_extension: Callable[[], None] | None = None,
        on_install_plugin: Callable[[], None] | None = None,
        on_set_login_item: Callable[[bool], None] | None = None,
        on_set_project_voice_auto: Callable[[bool], None] | None = None,
        on_set_project_voice: Callable[[str, str | None], None] | None = None,
        on_remove_project: Callable[[str], None] | None = None,
        on_reset_auto_project_voices: Callable[[], None] | None = None,
        on_preview_voice_name: Callable[[str], None] | None = None,
        on_close: Callable[[], None] | None = None,
    ):
        self._modes = modes
        self._mode_keys = list(modes.keys())
        self._speeds = speeds
        self._min_speed = min_speed
        self._max_speed = max_speed
        self._hotkey_labels = hotkey_labels
        self._auto_mute_labels = auto_mute_labels
        self._get_state = get_state
        self._on_set_mode = on_set_mode
        self._on_set_voice = on_set_voice
        self._on_preview_voice = on_preview_voice
        self._on_set_speed = on_set_speed
        self._on_set_selection_interrupt = on_set_selection_interrupt
        self._on_edit_hotkey = on_edit_hotkey
        self._on_clear_hotkey = on_clear_hotkey
        self._on_reset_hotkeys = on_reset_hotkeys
        self._on_set_auto_mute = on_set_auto_mute
        self._cjk_modes = cjk_modes or {}
        self._cjk_mode_keys = list(self._cjk_modes.keys())
        self._cjk_han_defaults = cjk_han_defaults or {}
        self._cjk_han_keys = list(self._cjk_han_defaults.keys())
        self._on_set_cjk_mode = on_set_cjk_mode
        self._on_set_cjk_han_default = on_set_cjk_han_default
        self._on_install_ja_dict = on_install_ja_dict
        self._pronunciation_rule_labels = pronunciation_rule_labels or {}
        self._on_set_pronunciation_rule = on_set_pronunciation_rule
        self._on_toggle_pronunciation = on_toggle_pronunciation
        self._on_upsert_pronunciation = on_upsert_pronunciation
        self._on_remove_pronunciation = on_remove_pronunciation
        self._on_open_pronunciations_file = on_open_pronunciations_file
        self._on_preview_text = on_preview_text
        self._on_copy_token = on_copy_token
        self._on_rotate_token = on_rotate_token
        self._on_reveal_extension = on_reveal_extension
        self._on_install_plugin = on_install_plugin
        self._on_set_login_item = on_set_login_item
        self._on_set_project_voice_auto = on_set_project_voice_auto
        self._on_set_project_voice = on_set_project_voice
        self._on_remove_project = on_remove_project
        self._on_reset_auto_project_voices = on_reset_auto_project_voices
        self._on_preview_voice_name = on_preview_voice_name
        self._on_close = on_close

        self._targets: list[Any] = []
        self._pron_targets: list[Any] = []
        self._proj_targets: list[Any] = []
        self._closed = False
        self._prev_policy = NSApp.activationPolicy()
        self._voice_sig: tuple[tuple[str, tuple[str, ...]], ...] | None = None
        self._pron_sig: tuple[tuple[str, str | None, bool], ...] | None = None
        self._proj_sig: tuple | None = None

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
        self._window.setTitle_("Lorikeet Settings")
        self._window.setReleasedWhenClosed_(False)

        tab_view = NSTabView.alloc().initWithFrame_(
            NSMakeRect(14, 14, _WIN_WIDTH - 28, _WIN_HEIGHT - 28)
        )
        tab_view.addTabViewItem_(
            self._make_tab("general", "General", self._build_general())
        )
        tab_view.addTabViewItem_(
            self._make_tab("projects", "Projects", self._build_projects())
        )
        tab_view.addTabViewItem_(
            self._make_tab("hotkeys", "Hotkeys", self._build_hotkeys())
        )
        tab_view.addTabViewItem_(
            self._make_tab("auto_mute", "Auto-mute", self._build_auto_mute())
        )
        tab_view.addTabViewItem_(
            self._make_tab(
                "pronunciations", "Pronunciations", self._build_pronunciations()
            )
        )
        tab_view.addTabViewItem_(
            self._make_tab("integrations", "Integrations", self._build_integrations())
        )
        self._window.contentView().addSubview_(tab_view)

        self._delegate = _PanelDelegate.alloc().initWithCallback_(self._handle_close)
        self._window.setDelegate_(self._delegate)

        _ensure_edit_menu()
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
        view.addSubview_(_label("What to speak", (20, 351, 120, 22), bold=True))
        seg = NSSegmentedControl.alloc().initWithFrame_(NSMakeRect(150, 348, 290, 26))
        seg.setSegmentCount_(len(self._mode_keys))
        seg_width = 290.0 / max(1, len(self._mode_keys))
        for idx, key in enumerate(self._mode_keys):
            seg.setLabel_forSegment_(self._modes[key], idx)
            seg.setWidth_forSegment_(seg_width, idx)
        self._keep_value_target(seg, self._handle_mode_changed)
        self._mode_seg = seg
        view.addSubview_(seg)

        # Voice
        view.addSubview_(_label("Voice", (20, 315, 120, 22), bold=True))
        popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
            NSMakeRect(150, 312, 210, 26), False
        )
        popup.setAutoenablesItems_(False)
        self._keep_value_target(popup, self._handle_voice_changed)
        self._voice_popup = popup
        view.addSubview_(popup)

        preview_btn = NSButton.alloc().initWithFrame_(NSMakeRect(368, 312, 72, 26))
        preview_btn.setTitle_("Preview")
        preview_btn.setBezelStyle_(NSBezelStyleRounded)
        self._keep_button_target(preview_btn, self._on_preview_voice)
        view.addSubview_(preview_btn)

        # Speed
        view.addSubview_(_label("Speed", (20, 278, 120, 22), bold=True))
        slider = NSSlider.alloc().initWithFrame_(NSMakeRect(150, 278, 225, 22))
        slider.setMinValue_(self._min_speed)
        slider.setMaxValue_(self._max_speed)
        slider.setContinuous_(False)
        self._keep_value_target(slider, self._handle_speed_slider)
        self._speed_slider = slider
        view.addSubview_(slider)

        self._speed_label = _label(
            "1×", (382, 278, 58, 22), size=13.0, bold=True, align=NSTextAlignmentRight
        )
        view.addSubview_(self._speed_label)

        self._speed_buttons: dict[float, NSButton] = {}
        speed_cols = 5
        btn_w = 54
        btn_h = 24
        gap = 5
        gap_y = 4
        for idx, sp in enumerate(self._speeds):
            row = idx // speed_cols
            col = idx % speed_cols
            x = 150 + col * (btn_w + gap)
            y = 246 - row * (btn_h + gap_y)
            btn = NSButton.alloc().initWithFrame_(NSMakeRect(x, y, btn_w, btn_h))
            btn.setTitle_(format_speed_label(sp))
            btn.setBezelStyle_(NSBezelStyleRounded)
            btn.setButtonType_(NSButtonTypePushOnPushOff)
            self._keep_button_target(btn, lambda s=sp: self._on_set_speed(s))
            self._speed_buttons[sp] = btn
            view.addSubview_(btn)

        # CJK text mode
        self._cjk_mode_seg = None
        if self._cjk_mode_keys:
            view.addSubview_(_label("CJK text", (20, 183, 120, 22), bold=True))
            cjk_seg = NSSegmentedControl.alloc().initWithFrame_(
                NSMakeRect(150, 180, 290, 26)
            )
            cjk_seg.setSegmentCount_(len(self._cjk_mode_keys))
            cjk_w = 290.0 / max(1, len(self._cjk_mode_keys))
            for idx, key in enumerate(self._cjk_mode_keys):
                cjk_seg.setLabel_forSegment_(self._cjk_modes[key], idx)
                cjk_seg.setWidth_forSegment_(cjk_w, idx)
            self._keep_value_target(cjk_seg, self._handle_cjk_mode_changed)
            self._cjk_mode_seg = cjk_seg
            view.addSubview_(cjk_seg)

        # Han / Kanji default language
        self._cjk_han_seg = None
        if self._cjk_han_keys:
            view.addSubview_(_label("Han / Kanji", (20, 151, 120, 22), bold=True))
            han_seg = NSSegmentedControl.alloc().initWithFrame_(
                NSMakeRect(150, 148, 290, 26)
            )
            han_seg.setSegmentCount_(len(self._cjk_han_keys))
            han_w = 290.0 / max(1, len(self._cjk_han_keys))
            for idx, key in enumerate(self._cjk_han_keys):
                han_seg.setLabel_forSegment_(self._cjk_han_defaults[key], idx)
                han_seg.setWidth_forSegment_(han_w, idx)
            self._keep_value_target(han_seg, self._handle_cjk_han_changed)
            self._cjk_han_seg = han_seg
            view.addSubview_(han_seg)

        view.addSubview_(_separator((20, 138, 420, 1)))

        # Optional Japanese dictionary install (hidden once installed)
        self._ja_dict_btn = None
        self._ja_dict_status = None
        if self._on_install_ja_dict is not None:
            ja_btn = NSButton.alloc().initWithFrame_(NSMakeRect(20, 96, 215, 26))
            ja_btn.setTitle_("Install Japanese Dictionary…")
            ja_btn.setBezelStyle_(NSBezelStyleRounded)
            self._keep_button_target(ja_btn, self._on_install_ja_dict)
            self._ja_dict_btn = ja_btn
            view.addSubview_(ja_btn)

            ja_status = _label(
                "",
                (243, 100, 200, 18),
                size=11.0,
                color=NSColor.secondaryLabelColor(),
            )
            self._ja_dict_status = ja_status
            view.addSubview_(ja_status)

        # Playback interrupt & Launch at Login toggles
        interrupt_cb = NSButton.alloc().initWithFrame_(NSMakeRect(20, 62, 275, 22))
        interrupt_cb.setButtonType_(NSButtonTypeSwitch)
        interrupt_cb.setTitle_("Interrupt on selection / clipboard")
        self._keep_value_target(interrupt_cb, self._handle_interrupt_toggled)
        self._interrupt_cb = interrupt_cb
        view.addSubview_(interrupt_cb)

        self._login_item_cb = None
        if self._on_set_login_item is not None:
            login_cb = NSButton.alloc().initWithFrame_(NSMakeRect(305, 62, 140, 22))
            login_cb.setButtonType_(NSButtonTypeSwitch)
            login_cb.setTitle_("Launch at Login")
            self._keep_value_target(login_cb, self._handle_login_item_toggled)
            self._login_item_cb = login_cb
            view.addSubview_(login_cb)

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
        row_step = 34 if len(self._hotkey_labels) > 5 else 42
        y = 264 if len(self._hotkey_labels) > 5 else 262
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

            y -= row_step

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
                "Automatically mute Lorikeet when these conditions are active. "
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

    def _build_pronunciations(self) -> NSView:
        view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, _TAB_W, _TAB_H))

        view.addSubview_(
            _label("Built-in normalization rules", (20, 328, 260, 20), bold=True)
        )
        self._pron_rule_checkboxes: dict[str, NSButton] = {}
        num_rule_rows = max(1, (len(self._pronunciation_rule_labels) + 1) // 2)
        row_step = 22 if num_rule_rows > 3 else 24
        top_cb_y = 304 if num_rule_rows > 3 else 302
        for idx, (rule_key, label) in enumerate(
            self._pronunciation_rule_labels.items()
        ):
            row = idx // 2
            col = idx % 2
            x = 20 if col == 0 else 235
            y = top_cb_y - row * row_step
            cb = NSButton.alloc().initWithFrame_(NSMakeRect(x, y, 205, 20))
            cb.setButtonType_(NSButtonTypeSwitch)
            cb.setTitle_(label)
            cb.setFont_(NSFont.systemFontOfSize_(12.0))
            self._keep_value_target(
                cb,
                lambda sender, k=rule_key: self._handle_pron_rule_toggled(k, sender),
            )
            self._pron_rule_checkboxes[rule_key] = cb
            view.addSubview_(cb)

        sep_y = top_cb_y - (num_rule_rows - 1) * row_step - 10
        view.addSubview_(_separator((20, sep_y, 420, 1)))

        dict_header_y = sep_y - 28
        view.addSubview_(
            _label("Custom dictionary", (20, dict_header_y, 220, 22), bold=True)
        )
        open_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(340, dict_header_y - 2, 100, 26)
        )
        open_btn.setTitle_("Open YAML…")
        open_btn.setBezelStyle_(NSBezelStyleRounded)
        self._keep_button_target(open_btn, self._handle_open_pron_file)
        view.addSubview_(open_btn)

        scroll_h = max(60, (dict_header_y - 6) - 102)
        self._pron_scroll_h = scroll_h
        scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(20, 102, 420, scroll_h))
        scroll.setHasVerticalScroller_(True)
        scroll.setBorderType_(1)  # NSLineBorder
        doc = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, 404, scroll_h))
        scroll.setDocumentView_(doc)
        self._pron_scroll = scroll
        self._pron_doc = doc
        view.addSubview_(scroll)

        self._pron_word_field = NSTextField.alloc().initWithFrame_(
            NSMakeRect(20, 64, 138, 24)
        )
        self._pron_word_field.setPlaceholderString_("Word (e.g. kubectl)")
        view.addSubview_(self._pron_word_field)

        self._pron_say_field = NSTextField.alloc().initWithFrame_(
            NSMakeRect(166, 64, 198, 24)
        )
        self._pron_say_field.setPlaceholderString_("Say as (e.g. cube c t l)")
        view.addSubview_(self._pron_say_field)

        add_btn = NSButton.alloc().initWithFrame_(NSMakeRect(372, 62, 68, 28))
        add_btn.setTitle_("Add")
        add_btn.setBezelStyle_(NSBezelStyleRounded)
        self._keep_button_target(add_btn, self._handle_add_pronunciation)
        view.addSubview_(add_btn)

        view.addSubview_(_separator((20, 50, 420, 1)))

        self._pron_preview_field = NSTextField.alloc().initWithFrame_(
            NSMakeRect(20, 16, 344, 24)
        )
        self._pron_preview_field.setPlaceholderString_(
            "Type text to preview how it sounds…"
        )
        view.addSubview_(self._pron_preview_field)

        play_btn = NSButton.alloc().initWithFrame_(NSMakeRect(372, 14, 68, 28))
        play_btn.setTitle_("Play")
        play_btn.setBezelStyle_(NSBezelStyleRounded)
        self._keep_button_target(play_btn, self._handle_preview_pronunciation)
        view.addSubview_(play_btn)

        return view

    def _build_integrations(self) -> NSView:
        w, h = _WIN_WIDTH - 48, _WIN_HEIGHT - 84
        view = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, w, h))

        y = 14
        view.addSubview_(
            _label(
                "Chrome Extension API Token",
                (20, y, w - 40, 18),
                bold=True,
                size=12,
            )
        )
        y += 22
        view.addSubview_(
            _label(
                "Paste this token into the Lorikeet Reader Chrome extension.",
                (20, y, w - 40, 16),
                color=NSColor.secondaryLabelColor(),
                size=11,
            )
        )
        y += 26
        self._token_field = NSTextField.alloc().initWithFrame_(
            NSMakeRect(20, y, w - 40, 24)
        )
        self._token_field.setEditable_(False)
        self._token_field.setSelectable_(True)
        self._token_field.setBezeled_(True)
        self._token_field.setDrawsBackground_(True)
        self._token_field.setFont_(NSFont.monospacedSystemFontOfSize_weight_(11, 0.0))
        view.addSubview_(self._token_field)

        y += 32
        copy_btn = NSButton.alloc().initWithFrame_(NSMakeRect(20, y, 120, 26))
        copy_btn.setTitle_("Copy Token")
        copy_btn.setBezelStyle_(NSBezelStyleRounded)
        if self._on_copy_token is not None:
            self._keep_button_target(copy_btn, self._on_copy_token)
        else:
            copy_btn.setEnabled_(False)
        view.addSubview_(copy_btn)

        rotate_btn = NSButton.alloc().initWithFrame_(NSMakeRect(148, y, 130, 26))
        rotate_btn.setTitle_("Rotate Token")
        rotate_btn.setBezelStyle_(NSBezelStyleRounded)
        if self._on_rotate_token is not None:
            self._keep_button_target(rotate_btn, self._on_rotate_token)
        else:
            rotate_btn.setEnabled_(False)
        view.addSubview_(rotate_btn)

        y += 38
        view.addSubview_(_separator((20, y, w - 40, 1)))
        y += 16
        view.addSubview_(
            _label(
                "Extension & Plugin Setup",
                (20, y, w - 40, 18),
                bold=True,
                size=12,
            )
        )
        y += 28
        ext_btn = NSButton.alloc().initWithFrame_(NSMakeRect(20, y, 220, 26))
        ext_btn.setTitle_("Get Chrome Extension…")
        ext_btn.setBezelStyle_(NSBezelStyleRounded)
        if self._on_reveal_extension is not None:
            self._keep_button_target(ext_btn, self._on_reveal_extension)
        else:
            ext_btn.setEnabled_(False)
        view.addSubview_(ext_btn)

        y += 34
        plugin_btn = NSButton.alloc().initWithFrame_(NSMakeRect(20, y, 220, 26))
        plugin_btn.setTitle_("Install Antigravity Plugin")
        plugin_btn.setBezelStyle_(NSBezelStyleRounded)
        if self._on_install_plugin is not None:
            self._keep_button_target(plugin_btn, self._on_install_plugin)
        else:
            plugin_btn.setEnabled_(False)
        view.addSubview_(plugin_btn)

        y += 38
        view.addSubview_(
            _label(
                "Rotating the token takes effect after restarting the service.",
                (20, y, w - 40, 16),
                color=NSColor.secondaryLabelColor(),
                size=11,
            )
        )
        return view

    def _build_projects(self) -> NSView:
        view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, _TAB_W, _TAB_H))

        auto_cb = NSButton.alloc().initWithFrame_(NSMakeRect(20, 350, 440, 22))
        auto_cb.setButtonType_(NSButtonTypeSwitch)
        auto_cb.setTitle_("Auto-assign distinct voices per project")
        auto_cb.setFont_(NSFont.boldSystemFontOfSize_(13.0))
        self._keep_value_target(auto_cb, self._handle_project_auto_toggled)
        self._project_auto_cb = auto_cb
        view.addSubview_(auto_cb)

        view.addSubview_(
            _label(
                "Each Antigravity workspace automatically gets its own voice. Override any project below.",
                (20, 326, 446, 20),
                size=11.0,
                color=NSColor.secondaryLabelColor(),
            )
        )

        scroll_h = 256
        scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(20, 58, 446, scroll_h))
        scroll.setHasVerticalScroller_(True)
        scroll.setBorderType_(1)  # NSLineBorder
        doc = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, 430, scroll_h))
        scroll.setDocumentView_(doc)
        self._proj_doc = doc
        self._proj_scroll_h = scroll_h
        view.addSubview_(scroll)

        add_btn = NSButton.alloc().initWithFrame_(NSMakeRect(20, 18, 128, 26))
        add_btn.setTitle_("Add Project…")
        add_btn.setBezelStyle_(NSBezelStyleRounded)
        self._keep_button_target(add_btn, self._handle_add_project)
        view.addSubview_(add_btn)

        reset_btn = NSButton.alloc().initWithFrame_(NSMakeRect(316, 18, 150, 26))
        reset_btn.setTitle_("Reset Auto Voices")
        reset_btn.setBezelStyle_(NSBezelStyleRounded)
        self._keep_button_target(reset_btn, self._handle_reset_auto_projects)
        view.addSubview_(reset_btn)

        return view

    def _populate_projects(
        self,
        rows: list[dict[str, Any]],
        voices: dict[str, list[str]],
        project_voice_auto: bool,
        default_voice: str,
    ) -> None:
        voice_entries = flatten_voice_groups(voices)
        sig = (
            bool(project_voice_auto),
            str(default_voice),
            tuple(
                (r["path"], r["pinned_voice"], r["auto_voice"], r["effective_voice"])
                for r in rows
            ),
            tuple((v, t) for v, t in voice_entries),
        )
        if sig == self._proj_sig:
            return
        self._proj_sig = sig

        for sub in list(self._proj_doc.subviews()):
            sub.removeFromSuperview()
        self._proj_targets.clear()

        min_h = getattr(self, "_proj_scroll_h", 256)
        if not rows:
            self._proj_doc.setFrameSize_((430, min_h))
            self._proj_doc.addSubview_(
                _label(
                    "No projects yet. Projects appear automatically when Antigravity speaks, or click Add Project…",
                    (14, max(20, (min_h - 36) // 2), 402, 36),
                    size=12.0,
                    color=NSColor.secondaryLabelColor(),
                    wraps=True,
                )
            )
            return

        row_h = 46
        total_h = max(min_h, len(rows) * row_h + 8)
        self._proj_doc.setFrameSize_((430, total_h))

        y = 4
        for row in rows:
            path = row["path"]
            effective = row["effective_voice"]
            self._proj_doc.addSubview_(
                _label(row["name"], (8, y + 4, 180, 18), size=12.5, bold=True)
            )
            self._proj_doc.addSubview_(
                _label(
                    format_project_path(path, max_len=30),
                    (8, y + 22, 180, 16),
                    size=10.5,
                    color=NSColor.secondaryLabelColor(),
                )
            )

            popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
                NSMakeRect(192, y + 10, 148, 24), False
            )
            popup.setAutoenablesItems_(False)
            popup.setFont_(NSFont.systemFontOfSize_(11.5))
            menu = popup.menu()

            auto_label = (
                f"Auto ({row['auto_voice']})"
                if project_voice_auto and row["auto_voice"]
                else f"Default ({default_voice})"
            )
            auto_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                auto_label, None, ""
            )
            auto_item.setRepresentedObject_("")
            menu.addItem_(auto_item)
            menu.addItem_(NSMenuItem.separatorItem())

            for voice_id, title in voice_entries:
                item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                    title, None, ""
                )
                if voice_id is None:
                    item.setEnabled_(False)
                else:
                    item.setRepresentedObject_(voice_id)
                menu.addItem_(item)

            target_obj = row["pinned_voice"] or ""
            for idx in range(popup.numberOfItems()):
                it = popup.itemAtIndex_(idx)
                if it.representedObject() == target_obj:
                    popup.selectItemAtIndex_(idx)
                    break

            t_pop = _ValueTarget.alloc().initWithCallback_(
                lambda sender, p=path: self._handle_project_voice_changed(p, sender)
            )
            self._proj_targets.append(t_pop)
            popup.setTarget_(t_pop)
            popup.setAction_("invoke:")
            self._proj_doc.addSubview_(popup)

            play_btn = NSButton.alloc().initWithFrame_(NSMakeRect(344, y + 10, 44, 24))
            play_btn.setTitle_("▶")
            play_btn.setBezelStyle_(NSBezelStyleRounded)
            play_btn.setFont_(NSFont.systemFontOfSize_(11.0))
            t_play = _ButtonTarget.alloc().initWithCallback_(
                lambda v=effective: self._handle_preview_project_voice(v)
            )
            self._proj_targets.append(t_play)
            play_btn.setTarget_(t_play)
            play_btn.setAction_("invoke:")
            self._proj_doc.addSubview_(play_btn)

            rm_btn = NSButton.alloc().initWithFrame_(NSMakeRect(392, y + 10, 32, 24))
            rm_btn.setTitle_("×")
            rm_btn.setBezelStyle_(NSBezelStyleRounded)
            rm_btn.setFont_(NSFont.systemFontOfSize_(12.0))
            t_rm = _ButtonTarget.alloc().initWithCallback_(
                lambda p=path: self._handle_remove_project(p)
            )
            self._proj_targets.append(t_rm)
            rm_btn.setTarget_(t_rm)
            rm_btn.setAction_("invoke:")
            self._proj_doc.addSubview_(rm_btn)

            y += row_h

    def _populate_pronunciations(
        self, entries: list[tuple[str, str | None, bool]]
    ) -> None:
        sig = tuple(
            (str(w), None if s is None else str(s), bool(e)) for w, s, e in entries
        )
        if sig == self._pron_sig:
            return
        self._pron_sig = sig

        for sub in list(self._pron_doc.subviews()):
            sub.removeFromSuperview()
        self._pron_targets.clear()

        min_h = getattr(self, "_pron_scroll_h", 104)
        if not sig:
            self._pron_doc.setFrameSize_((404, min_h))
            self._pron_doc.addSubview_(
                _label(
                    "No custom pronunciations yet. Add one below or open the YAML file.",
                    (12, max(16, (min_h - 28) // 2), 380, 28),
                    size=12.0,
                    color=NSColor.secondaryLabelColor(),
                    wraps=True,
                )
            )
            return

        row_h = 28
        total_h = max(min_h, len(sig) * row_h + 8)
        self._pron_doc.setFrameSize_((404, total_h))

        y = 4
        for word, say, enabled in sig:
            cb = NSButton.alloc().initWithFrame_(NSMakeRect(8, y + 3, 316, 20))
            cb.setButtonType_(NSButtonTypeSwitch)
            cb.setTitle_(format_pronunciation_entry(word, say))
            cb.setFont_(NSFont.systemFontOfSize_(12.0))
            cb.setState_(1 if enabled else 0)
            t_cb = _ValueTarget.alloc().initWithCallback_(
                lambda sender, w=word: self._handle_toggle_pronunciation(w, sender)
            )
            self._pron_targets.append(t_cb)
            cb.setTarget_(t_cb)
            cb.setAction_("invoke:")
            self._pron_doc.addSubview_(cb)

            rm_btn = NSButton.alloc().initWithFrame_(NSMakeRect(330, y + 1, 66, 24))
            rm_btn.setTitle_("Remove")
            rm_btn.setBezelStyle_(NSBezelStyleRounded)
            rm_btn.setFont_(NSFont.systemFontOfSize_(11.0))
            t_rm = _ButtonTarget.alloc().initWithCallback_(
                lambda w=word: self._handle_remove_pronunciation(w)
            )
            self._pron_targets.append(t_rm)
            rm_btn.setTarget_(t_rm)
            rm_btn.setAction_("invoke:")
            self._pron_doc.addSubview_(rm_btn)

            y += row_h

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

        if self._cjk_mode_seg is not None:
            cjk_mode = state.get("cjk_mode", "auto")
            if cjk_mode in self._cjk_mode_keys:
                self._cjk_mode_seg.setSelectedSegment_(
                    self._cjk_mode_keys.index(cjk_mode)
                )

        if self._cjk_han_seg is not None:
            cjk_han = state.get("cjk_han_default", "ja")
            if cjk_han in self._cjk_han_keys:
                self._cjk_han_seg.setSelectedSegment_(self._cjk_han_keys.index(cjk_han))

        if self._ja_dict_btn is not None and self._ja_dict_status is not None:
            installed = bool(state.get("ja_dict_installed", False))
            installing = bool(state.get("cjk_installing", False))
            status_text = str(state.get("cjk_install_status") or "")
            self._ja_dict_btn.setHidden_(installed)
            self._ja_dict_status.setHidden_(installed)
            if not installed:
                self._ja_dict_btn.setEnabled_(not installing)
                self._ja_dict_btn.setTitle_(
                    "Installing…" if installing else "Install Japanese Dictionary…"
                )
                self._ja_dict_status.setStringValue_(
                    status_text if installing else "Not installed (~526 MB)"
                )

        self._interrupt_cb.setState_(1 if state.get("selection_interrupt", True) else 0)
        if self._login_item_cb is not None:
            self._login_item_cb.setState_(
                1 if state.get("login_item_enabled", False) else 0
            )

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

        pron_rules = state.get("pronunciation_rules") or {}
        for rule_key, cb in self._pron_rule_checkboxes.items():
            cb.setState_(1 if pron_rules.get(rule_key, False) else 0)

        pron_entries = state.get("pronunciations") or []
        self._populate_pronunciations(pron_entries)

        project_auto = bool(state.get("project_voice_auto", True))
        self._project_auto_cb.setState_(1 if project_auto else 0)
        proj_rows = collect_project_rows(
            state.get("voice_projects"),
            state.get("auto_project_voices"),
            project_auto,
            state.get("voice", ""),
        )
        self._populate_projects(
            proj_rows,
            voices,
            project_auto,
            state.get("voice", ""),
        )

        if hasattr(self, "_token_field"):
            token = state.get("api_token") or ""
            self._token_field.setStringValue_(token)

    def _handle_mode_changed(self, sender) -> None:
        idx = int(sender.selectedSegment())
        if 0 <= idx < len(self._mode_keys):
            self._on_set_mode(self._mode_keys[idx])

    def _handle_cjk_mode_changed(self, sender) -> None:
        idx = int(sender.selectedSegment())
        if 0 <= idx < len(self._cjk_mode_keys) and self._on_set_cjk_mode is not None:
            self._on_set_cjk_mode(self._cjk_mode_keys[idx])

    def _handle_cjk_han_changed(self, sender) -> None:
        idx = int(sender.selectedSegment())
        if (
            0 <= idx < len(self._cjk_han_keys)
            and self._on_set_cjk_han_default is not None
        ):
            self._on_set_cjk_han_default(self._cjk_han_keys[idx])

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

    def _handle_login_item_toggled(self, sender) -> None:
        if self._on_set_login_item is not None:
            self._on_set_login_item(bool(sender.state()))

    def _handle_auto_mute_toggled(self, key: str, sender) -> None:
        self._on_set_auto_mute(key, bool(sender.state()))

    def _handle_pron_rule_toggled(self, key: str, sender) -> None:
        if self._on_set_pronunciation_rule is not None:
            self._on_set_pronunciation_rule(key, bool(sender.state()))

    def _handle_toggle_pronunciation(self, word: str, sender) -> None:
        if self._on_toggle_pronunciation is not None:
            self._on_toggle_pronunciation(word, bool(sender.state()))

    def _handle_remove_pronunciation(self, word: str) -> None:
        if self._on_remove_pronunciation is not None:
            self._on_remove_pronunciation(word)

    def _handle_add_pronunciation(self) -> None:
        word = str(self._pron_word_field.stringValue()).strip()
        say = str(self._pron_say_field.stringValue()).strip()
        if not word or not say:
            return
        if self._on_upsert_pronunciation is not None:
            self._on_upsert_pronunciation(word, say)
        self._pron_word_field.setStringValue_("")
        self._pron_say_field.setStringValue_("")

    def _handle_open_pron_file(self) -> None:
        if self._on_open_pronunciations_file is not None:
            self._on_open_pronunciations_file()

    def _handle_preview_pronunciation(self) -> None:
        text = str(self._pron_preview_field.stringValue()).strip()
        if not text:
            return
        if self._on_preview_text is not None:
            self._on_preview_text(text)

    def _handle_project_auto_toggled(self, sender) -> None:
        if self._on_set_project_voice_auto is not None:
            self._on_set_project_voice_auto(bool(sender.state()))

    def _handle_project_voice_changed(self, path: str, sender) -> None:
        item = sender.selectedItem()
        if item is None or self._on_set_project_voice is None:
            return
        voice_id = item.representedObject()
        self._on_set_project_voice(path, str(voice_id) if voice_id else None)

    def _handle_preview_project_voice(self, voice: str) -> None:
        if voice and self._on_preview_voice_name is not None:
            self._on_preview_voice_name(voice)

    def _handle_remove_project(self, path: str) -> None:
        if self._on_remove_project is not None:
            self._on_remove_project(path)

    def _handle_reset_auto_projects(self) -> None:
        if self._on_reset_auto_project_voices is not None:
            self._on_reset_auto_project_voices()

    def _handle_add_project(self) -> None:
        if self._on_set_project_voice is None:
            return
        panel = NSOpenPanel.openPanel()
        panel.setCanChooseFiles_(False)
        panel.setCanChooseDirectories_(True)
        panel.setAllowsMultipleSelection_(False)
        panel.setPrompt_("Add Project")
        if panel.runModal() == NSModalResponseOK:
            url = panel.URL()
            if url is not None:
                path = str(url.path())
                state = self._get_state()
                voice = state.get("voice") or "af_heart"
                self._on_set_project_voice(path, voice)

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
