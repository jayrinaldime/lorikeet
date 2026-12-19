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

from context_mute import (
    PollingWatcher,
    ScreenLockWatcher,
    is_focus_active,
    is_mic_active,
    load_auto_mute_prefs,
    save_auto_mute_prefs,
)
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
SPEED_STEP = 0.25
MIN_SPEED = 0.5
MAX_SPEED = 2.5
MODES = {"summary": "Summary only", "full": "Whole reply"}


def step_speed(
    current: float, delta: float, min_s: float = MIN_SPEED, max_s: float = MAX_SPEED
) -> float:
    """Nudge playback speed by delta, clamped to [min_s, max_s] without float drift."""
    return max(min_s, min(max_s, round(float(current) + float(delta), 2)))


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
        self.pause_item = rumps.MenuItem("Pause", callback=self.toggle_pause)
        self.stop_item = rumps.MenuItem(
            "Stop speaking", callback=lambda _: self.post("stop")
        )
        self.clear_queue_item = rumps.MenuItem(
            "Skip queued", callback=lambda _: self.post("clear_queue")
        )
        self.replay_last_item = rumps.MenuItem(
            "Replay last", callback=lambda _: self.post("replay", index=0)
        )
        self.recent_menu = rumps.MenuItem("Recent replies")
        self._last_history_sig = None
        self.paused = False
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
        self.speed_up_item = rumps.MenuItem(
            "Speed up", callback=lambda _: self.nudge_speed(SPEED_STEP)
        )
        self.speed_down_item = rumps.MenuItem(
            "Slow down", callback=lambda _: self.nudge_speed(-SPEED_STEP)
        )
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
            "speed_up": (
                "Speed up",
                self.speed_up_item,
                lambda: AppHelper.callAfter(self.nudge_speed, SPEED_STEP),
            ),
            "speed_down": (
                "Slow down",
                self.speed_down_item,
                lambda: AppHelper.callAfter(self.nudge_speed, -SPEED_STEP),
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
            (
                "Speed",
                [
                    *self.speeds.values(),
                    None,
                    self.speed_up_item,
                    self.speed_down_item,
                ],
            ),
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
            self.pause_item,
            self.clear_queue_item,
            self.stop_item,
            self.replay_last_item,
            self.recent_menu,
            rumps.MenuItem("Restart service", callback=self.restart),
            None,
            rumps.MenuItem("Quit menu icon", callback=self.quit_app),
        ]
        self.settings = {}
        self.hotkey_config = load_hotkeys(PREFS)
        self.hotkeys = HotkeyManager()
        self._register_hotkeys()
        self.auto_mute_prefs = load_auto_mute_prefs(PREFS)
        self.auto_mute_labels = {
            "screen_lock": "Screen lock",
            "mic": "Active microphone (calls)",
            "focus": "Focus / Do Not Disturb",
        }
        self.auto_mute_items = {
            key: rumps.MenuItem(label, callback=self._make_auto_mute_callback(key))
            for key, label in self.auto_mute_labels.items()
        }
        for key, item in self.auto_mute_items.items():
            item.state = bool(self.auto_mute_prefs.get(key, False))
        # Insert Auto-mute submenu right after Mute
        self.menu.insert_after(
            "Mute",
            ("Auto-mute", list(self.auto_mute_items.values())),
        )
        self.screen_lock_watcher = ScreenLockWatcher(
            lambda locked: AppHelper.callAfter(
                self._on_context_mute, "screen_lock", locked
            )
        )
        self.mic_watcher = PollingWatcher(
            is_mic_active,
            lambda active: AppHelper.callAfter(self._on_context_mute, "mic", active),
            interval=2.0,
        )
        self.focus_watcher = PollingWatcher(
            is_focus_active,
            lambda active: AppHelper.callAfter(self._on_context_mute, "focus", active),
            interval=5.0,
        )
        self._sync_auto_mute_watchers()
        self.timer = rumps.Timer(self.refresh, 3)
        self.timer.start()
        self.refresh(None)

    def _make_auto_mute_callback(self, key):
        def _callback(_sender):
            new_val = not bool(self.auto_mute_prefs.get(key, False))
            self.auto_mute_prefs[key] = new_val
            self.auto_mute_items[key].state = new_val
            save_auto_mute_prefs(self.auto_mute_prefs, PREFS)
            if not new_val:
                self._on_context_mute(key, False)
            self._sync_auto_mute_watchers()

        return _callback

    def _sync_auto_mute_watchers(self):
        if self.auto_mute_prefs.get("screen_lock"):
            self.screen_lock_watcher.start()
        else:
            self.screen_lock_watcher.stop()
        if self.auto_mute_prefs.get("mic"):
            self.mic_watcher.start()
        else:
            self.mic_watcher.stop()
        if self.auto_mute_prefs.get("focus"):
            self.focus_watcher.start()
        else:
            self.focus_watcher.stop()

    def _on_context_mute(self, reason: str, active: bool):
        log.info("Auto-mute %s -> %s", reason, active)
        self.post("auto_mute_set", reason=reason, active=bool(active))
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
        self.screen_lock_watcher.stop()
        self.mic_watcher.stop()
        self.focus_watcher.stop()
        rumps.quit_application()

    def set_icon(self, state):
        if (state, self.icon_name) == self.icon_state:
            return
        item = getattr(getattr(self, "_nsapp", None), "nsstatusitem", None)
        img = render(self.icon_name, state)
        if item is not None and img is not None:
            item.setImage_(img)
            self.icon_state = (state, self.icon_name)
        else:  # symbols unavailable: fall back to text
            self.title = {"on": "TTS", "muted": "TTS ✕", "off": "TTS ?"}[state]

    def set_badge(self, count: int):
        item = getattr(getattr(self, "_nsapp", None), "nsstatusitem", None)
        if item is not None and self.icon_state is not None:
            item.setTitle_(f" {count}" if count > 0 else "")

    def _refresh_recent_menu(self, items):
        sig = tuple((it["id"], it["preview"]) for it in items)
        if sig == self._last_history_sig:
            return
        self._last_history_sig = sig
        try:
            self.recent_menu.clear()
        except Exception:
            pass
        if not items:
            empty = rumps.MenuItem("No recent replies")
            empty.set_callback(None)
            self.recent_menu.add(empty)
            return
        for it in items:
            idx = it["index"]
            title = f"{idx + 1}. {it['preview']}"
            self.recent_menu.add(
                rumps.MenuItem(title, callback=self._make_replay_callback(idx))
            )

    def _make_replay_callback(self, index):
        def _callback(_sender):
            self.post("replay", index=index)

        return _callback

    def toggle_pause(self, _):
        resp = self.post("toggle_pause")
        if resp and resp.get("ok"):
            self.paused = bool(resp.get("paused", False))
            self.pause_item.title = "Resume" if self.paused else "Pause"
            self.refresh(None)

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
            hist = call("history")
        except Exception:
            self.set_icon("off")
            self.set_badge(0)
            self.status.title = "Service not running"
            return
        if not self.voices:
            self.build_voices(s["voices"])
        self.settings = s
        eff_muted = bool(s.get("effective_muted", s["muted"]))
        auto_reasons = s.get("auto_muted_reasons") or []
        self.set_icon("muted" if eff_muted else "on")
        busy = q["pending_chunks"] + q["ready_audio"]
        self.paused = bool(q.get("paused", False))
        self.pause_item.title = "Resume" if self.paused else "Pause"
        self.set_badge(busy)
        suffix = ""
        if self.paused:
            suffix = f" · paused ({busy} queued)" if busy else " · paused"
        elif auto_reasons:
            suffix = f" · auto-muted ({', '.join(auto_reasons)})"
        elif busy:
            suffix = f" · speaking ({busy} queued)"
        self.status.title = f"{s['voice']} · {s['speed']:g}×{suffix}"
        self.mute.state = s["muted"]
        for k, item in self.modes.items():
            item.state = s["mode"] == k
        for sp, item in self.speeds.items():
            item.state = abs(s["speed"] - sp) < 0.01
        for label, item in self.icon_items.items():
            item.state = ICON_CHOICES[label] == self.icon_name
        for n, item in self.voices.items():
            item.state = n == s["voice"]
        self._refresh_recent_menu(hist.get("items", []))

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
        self.post("speak", text=text, source="selection", force=True)

    def trigger_speak_clipboard(self):
        threading.Thread(target=self._speak_clipboard, daemon=True).start()

    def _speak_clipboard(self):
        text = read_clipboard_text()
        if not text.strip():
            return
        if self.selection_interrupt:
            self.post("stop")
        self.post("speak", text=text, source="clipboard", force=True)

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

    def nudge_speed(self, delta):
        current = self.settings.get("speed", 1.0)
        new_speed = step_speed(current, delta)
        if new_speed == current:
            return
        resp = self.post("settings_set", speed=new_speed)
        if resp and resp.get("ok"):
            self.settings["speed"] = resp.get("speed", new_speed)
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
