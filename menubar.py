#!/usr/bin/env python3
"""Menu-bar controller for the Kokoro TTS service."""
import json
import os
import subprocess
from pathlib import Path

import rumps
from AppKit import NSBezierPath, NSColor, NSCompositingOperationSourceOver, NSImage, NSZeroRect

from kokoro_client import call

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
    PREFS.write_text(json.dumps({"icon": name}))


def symbol(name):
    img = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, "Kokoro TTS")
    if img:
        img.setTemplate_(True)  # monochrome, follows light/dark menu bar like other icons
    return img


def render(name, state):
    """Template image for the status item. 'muted' = faded with a slash; 'off' = faded."""
    base = symbol(name) or symbol(DEFAULT_ICON)
    if base is None or state == "on":
        return base
    size = base.size()

    def draw(rect):
        base.drawInRect_fromRect_operation_fraction_(rect, NSZeroRect, NSCompositingOperationSourceOver, 0.4)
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
        self.icon_items = {label: rumps.MenuItem(label, callback=self.pick_icon) for label in ICON_CHOICES}
        self.status = rumps.MenuItem("Starting…")
        self.mute = rumps.MenuItem("Mute", callback=self.toggle_mute)
        self.modes = {k: rumps.MenuItem(v, callback=self.set_mode) for k, v in MODES.items()}
        self.speeds = {s: rumps.MenuItem(f"{s:g}×", callback=self.set_speed) for s in SPEEDS}
        self.voice_menu = rumps.MenuItem("Voice")
        self.voices = {}
        self.menu = [
            self.status, None, self.mute, None,
            ("What to speak", list(self.modes.values())),
            ("Speed", list(self.speeds.values())),
            self.voice_menu,
            ("Menu bar icon", list(self.icon_items.values())), None,
            rumps.MenuItem("Stop speaking", callback=lambda _: self.post("stop")),
            rumps.MenuItem("Restart service", callback=self.restart),
            None,
            rumps.MenuItem("Quit menu icon", callback=rumps.quit_application),
        ]
        self.settings = {}
        self.timer = rumps.Timer(self.refresh, 3)
        self.timer.start()
        self.refresh(None)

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
            self.set_icon("off"); self.status.title = "Service not running"
            return
        if not self.voices:
            self.build_voices(s["voices"])
        self.settings = s
        self.set_icon("muted" if s["muted"] else "on")
        busy = q["pending_chunks"] + q["ready_audio"]
        self.status.title = f"{s['voice']} · {s['speed']:g}×" + (f" · speaking ({busy} queued)" if busy else "")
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

    def set_mode(self, sender):
        key = next(k for k, v in MODES.items() if v == sender.title)
        self.post("settings_set", mode=key); self.refresh(None)

    def set_speed(self, sender):
        self.post("settings_set", speed=float(sender.title.rstrip("×"))); self.refresh(None)

    def set_voice(self, sender):
        self.post("settings_set", voice=sender.title)
        self.post("speak", text="This is how I sound.", force=True)
        self.refresh(None)

    def restart(self, _):
        subprocess.Popen(["/bin/launchctl", "kickstart", "-k", f"gui/{os.getuid()}/com.user.kokoro-tts"])


if __name__ == "__main__":
    KokoroBar().run()
