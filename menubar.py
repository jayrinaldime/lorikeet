#!/usr/bin/env python3
"""Menu-bar controller for the Kokoro TTS service."""

import json
import logging
import os
import subprocess
import threading
from pathlib import Path

import rumps
from AppKit import (
    NSBezierPath,
    NSColor,
    NSCompositingOperationSourceOver,
    NSImage,
    NSZeroRect,
)
from PyObjCTools import AppHelper

from hotkey_recorder import record_hotkey, show_warning_alert
from hotkeys import (
    DEFAULT_HOTKEYS,
    HotkeyManager,
    format_hotkey,
    load_hotkeys,
    save_hotkey,
)
from kokoro_client import call
from selection import (
    ACCESSIBILITY_INSTRUCTIONS,
    capture_selected_text,
    is_accessibility_trusted,
    read_clipboard_text,
)

log = logging.getLogger(__name__)

SPEEDS = [1.0, 1.25, 1.5, 1.75, 2.0]
MODES = {"summary": "Summary only", "full": "Whole reply"}


PREFS = Path.home() / ".kokoro-tts" / "menubar.json"
ICON_CHOICES = {  # label -> SF Symbol
    "Mouth": "mouth.fill",
    "Mouth (outline)": "mouth",
    "Sound wave": "waveform",
    "Speech bubble": "text.bubble.fill",
    "Quote bubble": "quote.bubble.fill",
    "Person talking": "person.wave.2.fill",
    "Captions": "captions.bubble.fill",
    "Microphone": "mic.fill",
    "Sparkles": "sparkles",
    "Speaker": "speaker.wave.2.fill",
}
DEFAULT_ICON = "mouth.fill"


def load_icon_choice():
    try:
        return json.loads(PREFS.read_text()).get("icon", DEFAULT_ICON)
    except Exception:
        return DEFAULT_ICON


def save_icon_choice(name):
    PREFS.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(PREFS.read_text())
        if not isinstance(data, dict):
            data = {}
    except (OSError, json.JSONDecodeError):
        data = {}
    data["icon"] = name
    PREFS.write_text(json.dumps(data, indent=2))


def load_selection_interrupt():
    try:
        val = json.loads(PREFS.read_text()).get("selection_interrupt", True)
        return val if isinstance(val, bool) else True
    except (OSError, json.JSONDecodeError):
        return True


def save_selection_interrupt(enabled):
    PREFS.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(PREFS.read_text())
        if not isinstance(data, dict):
            data = {}
    except (OSError, json.JSONDecodeError):
        data = {}
    data["selection_interrupt"] = bool(enabled)
    PREFS.write_text(json.dumps(data, indent=2))


def _label_with_hint(label, combo):
    hint = format_hotkey(combo)
    return f"{label} ({hint})" if hint else label


def symbol(name):
    img = NSImage.imageWithSystemSymbolName_accessibilityDescription_(
        name, "Kokoro TTS"
    )
    if img:
        img.setTemplate_(
            True
        )  # monochrome, follows light/dark menu bar like other icons
    return img


def render(name, state):
    """Template image for the status item. 'muted' = faded with a slash; 'off' = faded."""
    base = symbol(name) or symbol(DEFAULT_ICON)
    if base is None or state == "on":
        return base
    size = base.size()

    def draw(rect):
        base.drawInRect_fromRect_operation_fraction_(
            rect, NSZeroRect, NSCompositingOperationSourceOver, 0.4
        )
        if state == "muted":
            path = NSBezierPath.bezierPath()
            path.moveToPoint_((2, 2))
            path.lineToPoint_((rect.size.width - 2, rect.size.height - 2))
            path.setLineWidth_(1.6)
            NSColor.blackColor().set()
            path.stroke()
        return True

    img = NSImage.imageWithSize_flipped_drawingHandler_(size, False, draw)
    img.setTemplate_(True)
    return img


class KokoroBar(rumps.App):
    def __init__(self):
        super().__init__("Kokoro", title="TTS", quit_button=None)
        self.icon_state = None
        self.icon_name = load_icon_choice()
        self.icon_items = {
            label: rumps.MenuItem(label, callback=self.pick_icon)
            for label in ICON_CHOICES
        }
        self.status = rumps.MenuItem("Starting…")
        self.mute = rumps.MenuItem("Mute", callback=self.toggle_mute)
        self.stop_item = rumps.MenuItem(
            "Stop speaking", callback=lambda _: self.post("stop")
        )
        self.speak_selection_item = rumps.MenuItem(
            "Speak selection", callback=lambda _: self.trigger_speak_selection()
        )
        self.speak_clipboard_item = rumps.MenuItem(
            "Speak clipboard", callback=lambda _: self.trigger_speak_clipboard()
        )
        self.selection_interrupt = load_selection_interrupt()
        self.selection_interrupt_item = rumps.MenuItem(
            "Interrupt playback for selection",
            callback=self.toggle_selection_interrupt,
        )
        self.selection_interrupt_item.state = self.selection_interrupt
        self._accessibility_warned = False
        self.modes = {
            k: rumps.MenuItem(v, callback=self.set_mode) for k, v in MODES.items()
        }
        self.speeds = {
            s: rumps.MenuItem(f"{s:g}×", callback=self.set_speed) for s in SPEEDS
        }
        self.voice_menu = rumps.MenuItem("Voice")
        self.voices = {}
        self.hotkey_actions = {
            "stop": ("Stop speaking", self.stop_item, lambda: self.post("stop")),
            "mute": (
                "Mute",
                self.mute,
                lambda: AppHelper.callAfter(self.toggle_mute, None),
            ),
            # Disabled in menu bar until Kokoro is packaged as KokoroVoice.app (Epic 16),
            # so Accessibility permission is scoped to Kokoro instead of shared Python.
            # "selection": (
            #     "Speak selection",
            #     self.speak_selection_item,
            #     self.trigger_speak_selection,
            # ),
            "clipboard": (
                "Speak clipboard",
                self.speak_clipboard_item,
                self.trigger_speak_clipboard,
            ),
        }
        self.hotkey_items = {
            name: rumps.MenuItem(label, callback=self._make_edit_hotkey_callback(name))
            for name, (label, _, _) in self.hotkey_actions.items()
        }
        self.menu = [
            self.status,
            None,
            self.mute,
            None,
            ("What to speak", list(self.modes.values())),
            ("Speed", list(self.speeds.values())),
            self.voice_menu,
            ("Menu bar icon", list(self.icon_items.values())),
            (
                "Hotkeys",
                [
                    *self.hotkey_items.values(),
                    None,
                    rumps.MenuItem("Reset to defaults", callback=self.reset_hotkeys),
                ],
            ),
            None,
            # self.speak_selection_item,  # re-enable with KokoroVoice.app (Epic 16)
            self.speak_clipboard_item,
            self.selection_interrupt_item,
            self.stop_item,
            rumps.MenuItem("Restart service", callback=self.restart),
            None,
            rumps.MenuItem("Quit menu icon", callback=self.quit_app),
        ]
        self.settings = {}
        self.hotkey_config = load_hotkeys(PREFS)
        self.hotkeys = HotkeyManager()
        self._register_hotkeys()
        self.timer = rumps.Timer(self.refresh, 3)
        self.timer.start()
        self.refresh(None)

    def _make_edit_hotkey_callback(self, name):
        def _callback(_sender):
            self.edit_hotkey(name)

        return _callback

    def _register_hotkeys(self):
        self.hotkeys.unregister_all()
        for name, (label, menu_item, cb) in self.hotkey_actions.items():
            combo = self.hotkey_config.get(name, "")
            registered = self.hotkeys.register(name, combo, cb) if combo else False
            active_combo = combo if registered else ""
            menu_item.title = _label_with_hint(label, active_combo)
            hint = format_hotkey(active_combo) or "None"
            self.hotkey_items[name].title = f"{label}: {hint}"

    def edit_hotkey(self, name):
        label, _, _ = self.hotkey_actions[name]
        previous_combo = self.hotkey_config.get(name, "")
        self.hotkeys.unregister_all()

        def _on_result(action, new_combo):
            if action == "cancel":
                self._register_hotkeys()
                return

            if action == "clear":
                self.hotkey_config[name] = ""
                save_hotkey(name, "", PREFS)
                self._register_hotkeys()
                return

            # Try registering the new binding first; roll back on conflict.
            _, _, cb = self.hotkey_actions[name]
            if self.hotkeys.register(name, new_combo, cb):
                self.hotkey_config[name] = new_combo
                save_hotkey(name, new_combo, PREFS)
                self._register_hotkeys()
            else:
                self.hotkey_config[name] = previous_combo
                self._register_hotkeys()
                show_warning_alert(
                    "Shortcut Unavailable",
                    f"Could not register {format_hotkey(new_combo)} for {label}.\n"
                    "It may already be used by another application. Kept the previous shortcut.",
                )

        record_hotkey(label, previous_combo, _on_result)

    def reset_hotkeys(self, _):
        for name in self.hotkey_actions:
            default_combo = DEFAULT_HOTKEYS.get(name, "")
            self.hotkey_config[name] = default_combo
            save_hotkey(name, default_combo, PREFS)
        self._register_hotkeys()

    def quit_app(self, _):
        self.hotkeys.unregister_all()
        rumps.quit_application()

    def set_icon(self, state):
        if (state, self.icon_name) == self.icon_state:
            return
        item = getattr(getattr(self, "_nsapp", None), "nsstatusitem", None)
        img = render(self.icon_name, state)
        if item is not None and img is not None:
            item.setImage_(img)
            item.setTitle_("")
            self.icon_state = (state, self.icon_name)
        else:  # symbols unavailable: fall back to text
            self.title = {"on": "TTS", "muted": "TTS ✕", "off": "TTS ?"}[state]

    def post(self, cmd, **args):
        try:
            return call(cmd, **args)
        except Exception:
            rumps.notification("Kokoro", "Service not reachable", "Try: kokoro restart")

    def build_voices(self, groups):
        for group, names in groups.items():
            sub = rumps.MenuItem(group)
            for n in names:
                item = rumps.MenuItem(n, callback=self.set_voice)
                self.voices[n] = item
                sub.add(item)
            self.voice_menu.add(sub)

    def refresh(self, _):
        try:
            s = call("settings_get")
            q = call("queue")
        except Exception:
            self.set_icon("off")
            self.status.title = "Service not running"
            return
        if not self.voices:
            self.build_voices(s["voices"])
        self.settings = s
        self.set_icon("muted" if s["muted"] else "on")
        busy = q["pending_chunks"] + q["ready_audio"]
        self.status.title = f"{s['voice']} · {s['speed']:g}×" + (
            f" · speaking ({busy} queued)" if busy else ""
        )
        self.mute.state = s["muted"]
        for k, item in self.modes.items():
            item.state = s["mode"] == k
        for sp, item in self.speeds.items():
            item.state = abs(s["speed"] - sp) < 0.01
        for label, item in self.icon_items.items():
            item.state = ICON_CHOICES[label] == self.icon_name
        for n, item in self.voices.items():
            item.state = n == s["voice"]

    def pick_icon(self, sender):
        self.icon_name = ICON_CHOICES[sender.title]
        save_icon_choice(self.icon_name)
        self.refresh(None)

    def toggle_mute(self, _):
        target = not self.settings.get("muted", False)
        resp = self.post("settings_set", muted=target)
        if resp and resp.get("ok"):
            self.settings["muted"] = resp.get("muted", target)
            self.mute.state = self.settings["muted"]
            self.set_icon("muted" if self.settings["muted"] else "on")
            self.refresh(None)

    def trigger_speak_selection(self):
        threading.Thread(target=self._speak_selection, daemon=True).start()

    def _speak_selection(self):
        if not is_accessibility_trusted():
            log.warning(ACCESSIBILITY_INSTRUCTIONS)
            if not self._accessibility_warned:
                self._accessibility_warned = True
                AppHelper.callAfter(
                    rumps.notification,
                    "Kokoro",
                    "Accessibility permission needed",
                    "Enable in System Settings → Privacy & Security → Accessibility.",
                )
            return
        self._accessibility_warned = False
        text = capture_selected_text(is_trusted=True)
        if not text.strip():
            return
        if self.selection_interrupt:
            self.post("stop")
        self.post("speak", text=text, force=True)

    def trigger_speak_clipboard(self):
        threading.Thread(target=self._speak_clipboard, daemon=True).start()

    def _speak_clipboard(self):
        text = read_clipboard_text()
        if not text.strip():
            return
        if self.selection_interrupt:
            self.post("stop")
        self.post("speak", text=text, force=True)

    def toggle_selection_interrupt(self, _):
        self.selection_interrupt = not self.selection_interrupt
        self.selection_interrupt_item.state = self.selection_interrupt
        save_selection_interrupt(self.selection_interrupt)

    def set_mode(self, sender):
        key = next(k for k, v in MODES.items() if v == sender.title)
        self.post("settings_set", mode=key)
        self.refresh(None)

    def set_speed(self, sender):
        self.post("settings_set", speed=float(sender.title.rstrip("×")))
        self.refresh(None)

    def set_voice(self, sender):
        self.post("settings_set", voice=sender.title)
        self.post("speak", text="This is how I sound.", force=True)
        self.refresh(None)

    def restart(self, _):
        subprocess.Popen(
            [
                "/bin/launchctl",
                "kickstart",
                "-k",
                f"gui/{os.getuid()}/com.user.kokoro-tts",
            ]
        )


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    KokoroBar().run()
