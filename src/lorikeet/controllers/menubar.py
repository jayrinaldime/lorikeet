#!/usr/bin/env python3
"""Menu-bar controller for the Lorikeet service."""

import atexit
import logging
import os
import signal
import subprocess
import sys
import threading

import rumps
from AppKit import (
    NSApplication,
    NSApplicationActivationPolicyAccessory,
    NSImage,
)
from PyObjCTools import AppHelper

from ..models import prefs as _prefs_model
from ..models import pronunciations
from ..models.prefs import PREFS_PATH as PREFS
from ..models.settings import MAX_SPEED, MIN_SPEED
from ..views.hotkey_recorder import record_hotkey, show_warning_alert
from ..views.menu_icon import render
from ..views.settings_window import open_settings_window, refresh_settings_window
from .app_runtime import (
    ServerProcessManager,
    ensure_api_token,
    get_app_executable,
    get_chrome_extension_dir,
    get_plugin_source_dir,
    get_resources_dir,
    install_antigravity_plugin,
    is_embedded_app,
    is_login_item_enabled,
    rotate_api_token,
    set_login_item_enabled,
)
from .cjk_setup import (
    ensure_cjk_on_sys_path,
    install_japanese_dict,
    is_ja_dict_installed,
)
from .context_mute import (
    PollingWatcher,
    ScreenLockWatcher,
    is_focus_active,
    is_mic_active,
    load_auto_mute_prefs,
    save_auto_mute_prefs,
)
from .hotkeys import (
    DEFAULT_HOTKEYS,
    HotkeyManager,
    format_hotkey,
    load_hotkeys,
    save_hotkey,
)
from .lorikeet_client import call
from .selection import (
    ACCESSIBILITY_INSTRUCTIONS,
    capture_selected_text,
    is_accessibility_trusted,
    read_clipboard_text,
)

log = logging.getLogger(__name__)

SPEEDS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]
SPEED_STEP = 0.25
MODES = {"summary": "Summary only", "full": "Whole reply"}
CJK_MODES = {"auto": "Auto (read aloud)", "skip": "Skip"}
CJK_HAN_DEFAULTS = {"ja": "Japanese", "zh": "Chinese"}
PRONUNCIATION_RULE_LABELS = {
    "roman_headings": "Roman headings (Ch. IV → 4)",
    "references": "References (Fig. 3 → Figure 3)",
    "version_numbers": "Version numbers (v1.2 → 1 pt 2)",
    "units_and_ranges": "Units & ranges (10–20ms)",
    "commit_hashes": 'Hashes & UUIDs → "hash"',
    "filenames": "Filenames (hello.txt → dot t x t)",
    "code_identifiers": "Identifiers (camelCase / snake_case)",
    "citations": "Strip citations & footnotes",
}


def step_speed(
    current: float, delta: float, min_s: float = MIN_SPEED, max_s: float = MAX_SPEED
) -> float:
    """Nudge playback speed by delta, clamped to [min_s, max_s] without float drift."""
    return max(min_s, min(max_s, round(float(current) + float(delta), 2)))


def load_selection_interrupt():
    return _prefs_model.load_selection_interrupt(PREFS)


def save_selection_interrupt(enabled):
    _prefs_model.save_selection_interrupt(enabled, PREFS)


def configure_logging() -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if is_embedded_app():
        from .app_runtime import DEFAULT_LOG_PATH

        DEFAULT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(DEFAULT_LOG_PATH))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def _label_with_hint(label, combo):
    hint = format_hotkey(combo)
    return f"{label} ({hint})" if hint else label


class LorikeetBar(rumps.App):
    def __init__(self):
        super().__init__("Lorikeet", title="TTS", quit_button=None)
        ensure_cjk_on_sys_path()
        self._cjk_installing = False
        self._cjk_install_status = ""
        self.icon_state = None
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
        self._accessibility_warned = False
        self.settings_item = rumps.MenuItem("Settings…", callback=self.open_settings)
        self.embedded = is_embedded_app()
        self.server_manager = ServerProcessManager() if self.embedded else None
        if self.server_manager is not None:
            self.server_manager.start()
            atexit.register(self._cleanup_server)
            try:
                signal.signal(signal.SIGTERM, self._handle_sigterm)
            except ValueError:
                pass
        self.hotkey_actions = {
            "stop": ("Stop speaking", self.stop_item, lambda: self.post("stop")),
            "mute": (
                "Mute",
                self.mute,
                lambda: AppHelper.callAfter(self.toggle_mute, None),
            ),
            "clipboard": (
                "Speak clipboard",
                self.speak_clipboard_item,
                self.trigger_speak_clipboard,
            ),
            "speed_up": (
                "Speed up",
                None,
                lambda: AppHelper.callAfter(self.nudge_speed, SPEED_STEP),
            ),
            "speed_down": (
                "Slow down",
                None,
                lambda: AppHelper.callAfter(self.nudge_speed, -SPEED_STEP),
            ),
        }
        if self.embedded:
            # Accessibility permission is scoped to Lorikeet.app rather than shared Python.
            self.hotkey_actions["selection"] = (
                "Speak selection",
                self.speak_selection_item,
                self.trigger_speak_selection,
            )
        self._active_hotkeys = {}
        self.auto_mute_prefs = load_auto_mute_prefs(PREFS)
        self.auto_mute_labels = {
            "screen_lock": "Screen lock",
            "mic": "Active microphone (calls)",
            "focus": "Focus / Do Not Disturb",
        }
        menu_items = [
            self.status,
            None,
            self.mute,
            self.pause_item,
            self.clear_queue_item,
            self.stop_item,
        ]
        if self.embedded:
            menu_items.append(self.speak_selection_item)
        menu_items.extend(
            [
                self.speak_clipboard_item,
                None,
                self.replay_last_item,
                self.recent_menu,
                None,
                self.settings_item,
                rumps.MenuItem("Restart service", callback=self.restart),
                None,
                rumps.MenuItem("Quit Lorikeet", callback=self.quit_app),
            ]
        )
        self.menu = menu_items
        self.settings = {}
        self.hotkey_config = load_hotkeys(PREFS)
        self.hotkeys = HotkeyManager()
        self._register_hotkeys()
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
        self._app_activated = False
        self.refresh(None)

    def _ensure_accessory_app(self):
        if self._app_activated:
            return
        try:
            nsapp = NSApplication.sharedApplication()
            before = nsapp.activationPolicy()
            nsapp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
            res = get_resources_dir()
            icon_path = res / "AppIcon.icns" if res is not None else None
            if icon_path is not None and icon_path.exists():
                img = NSImage.alloc().initWithContentsOfFile_(str(icon_path))
                if img is not None:
                    nsapp.setApplicationIconImage_(img)
            item = getattr(getattr(self, "_nsapp", None), "nsstatusitem", None)
            log.info(
                "Activated accessory app (policy %s -> %s, statusitem=%s, visible=%s, embedded=%s)",
                before,
                nsapp.activationPolicy(),
                bool(item),
                item.isVisible() if item is not None else None,
                self.embedded,
            )
            self._app_activated = True
        except Exception:
            log.exception("Failed to configure NSApplication accessory policy")

    def _settings_state(self):
        pron_entries, pron_rules = pronunciations.list_entries()
        return {
            "mode": self.settings.get("mode", "summary"),
            "cjk_mode": self.settings.get("cjk_mode", "auto"),
            "cjk_han_default": self.settings.get("cjk_han_default", "ja"),
            "ja_dict_installed": is_ja_dict_installed(),
            "cjk_installing": self._cjk_installing,
            "cjk_install_status": self._cjk_install_status,
            "voice": self.settings.get("voice", ""),
            "voices": self.settings.get("voices", {}),
            "project_voice_auto": self.settings.get("project_voice_auto", True),
            "voice_projects": dict(self.settings.get("voice_projects") or {}),
            "auto_project_voices": dict(self.settings.get("auto_project_voices") or {}),
            "speed": self.settings.get("speed", 1.0),
            "selection_interrupt": self.selection_interrupt,
            "hotkeys": dict(self._active_hotkeys),
            "auto_mute_prefs": dict(self.auto_mute_prefs),
            "auto_muted_reasons": list(self.settings.get("auto_muted_reasons") or []),
            "pronunciations": pron_entries,
            "pronunciation_rules": pron_rules,
            "api_token": ensure_api_token(),
            "login_item_enabled": is_login_item_enabled(),
        }

    def open_settings(self, _):
        open_settings_window(
            modes=MODES,
            cjk_modes=CJK_MODES,
            cjk_han_defaults=CJK_HAN_DEFAULTS,
            speeds=SPEEDS,
            min_speed=MIN_SPEED,
            max_speed=MAX_SPEED,
            hotkey_labels={
                name: label for name, (label, _, _) in self.hotkey_actions.items()
            },
            auto_mute_labels=self.auto_mute_labels,
            get_state=self._settings_state,
            on_set_mode=self.set_mode_key,
            on_set_cjk_mode=self.set_cjk_mode_key,
            on_set_cjk_han_default=self.set_cjk_han_default_key,
            on_install_ja_dict=self.install_ja_dict,
            on_set_voice=self.set_voice_name,
            on_preview_voice=self.preview_voice,
            on_set_speed=self.set_speed_value,
            on_set_selection_interrupt=self.set_selection_interrupt,
            on_edit_hotkey=self.edit_hotkey,
            on_clear_hotkey=self.clear_hotkey,
            on_reset_hotkeys=lambda: self.reset_hotkeys(None),
            on_set_auto_mute=self.set_auto_mute,
            pronunciation_rule_labels=PRONUNCIATION_RULE_LABELS,
            on_set_pronunciation_rule=self.set_pronunciation_rule,
            on_toggle_pronunciation=self.toggle_pronunciation,
            on_upsert_pronunciation=self.upsert_pronunciation,
            on_remove_pronunciation=self.remove_pronunciation,
            on_open_pronunciations_file=self.open_pronunciations_file,
            on_preview_text=self.preview_text,
            on_copy_token=lambda: self.copy_api_token(None),
            on_rotate_token=lambda: self.rotate_token(None),
            on_reveal_extension=lambda: self.reveal_chrome_extension(None),
            on_install_plugin=lambda: self.install_plugin(None),
            on_set_login_item=self.set_login_item if self.embedded else None,
            on_set_project_voice_auto=self.set_project_voice_auto,
            on_set_project_voice=self.set_project_voice,
            on_remove_project=self.remove_project_voice,
            on_reset_auto_project_voices=self.reset_auto_project_voices,
            on_preview_voice_name=self.preview_voice_name,
        )

    def set_pronunciation_rule(self, rule: str, enabled: bool):
        pronunciations.set_rule_enabled(
            pronunciations.DEFAULT_DICT_PATH, rule, bool(enabled)
        )
        refresh_settings_window()

    def toggle_pronunciation(self, word: str, enabled: bool):
        pronunciations.set_word_enabled(
            pronunciations.DEFAULT_DICT_PATH, word, bool(enabled)
        )
        refresh_settings_window()

    def upsert_pronunciation(self, word: str, say: str):
        pronunciations.upsert_word(
            pronunciations.DEFAULT_DICT_PATH, word, say, enabled=True
        )
        refresh_settings_window()

    def remove_pronunciation(self, word: str):
        pronunciations.remove_word(pronunciations.DEFAULT_DICT_PATH, word)
        refresh_settings_window()

    def open_pronunciations_file(self):
        target = pronunciations.ensure_dictionary_file(pronunciations.DEFAULT_DICT_PATH)
        subprocess.Popen(["open", "-t", str(target)])

    def preview_text(self, text: str):
        cleaned = text.strip()
        if cleaned:
            self.post("speak", text=cleaned, force=True)

    def set_auto_mute(self, key: str, enabled: bool):
        new_val = bool(enabled)
        self.auto_mute_prefs[key] = new_val
        save_auto_mute_prefs(self.auto_mute_prefs, PREFS)
        if not new_val:
            self._on_context_mute(key, False)
        self._sync_auto_mute_watchers()
        refresh_settings_window()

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

    def _register_hotkeys(self):
        self.hotkeys.unregister_all()
        self._active_hotkeys = {}
        for name, (label, menu_item, cb) in self.hotkey_actions.items():
            combo = self.hotkey_config.get(name, "")
            registered = self.hotkeys.register(name, combo, cb) if combo else False
            active_combo = combo if registered else ""
            self._active_hotkeys[name] = active_combo
            if menu_item is not None:
                menu_item.title = _label_with_hint(label, active_combo)
        refresh_settings_window()

    def clear_hotkey(self, name):
        self.hotkey_config[name] = ""
        save_hotkey(name, "", PREFS)
        self._register_hotkeys()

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

    def set_icon(self, state):
        if state == self.icon_state:
            return
        item = getattr(getattr(self, "_nsapp", None), "nsstatusitem", None)
        img = render(state)
        if item is not None and img is not None:
            item.setImage_(img)
            self.icon_state = state
        else:  # icons unavailable: fall back to text
            self.title = {"on": "TTS", "muted": "TTS ✕", "off": "TTS ?"}[state]

    def set_badge(self, count: int):
        item = getattr(getattr(self, "_nsapp", None), "nsstatusitem", None)
        if item is not None and self.icon_state is not None:
            item.setTitle_(f" {count}" if count > 0 else "")

    def _refresh_recent_menu(self, items):
        sig = tuple((it["id"], it["preview"], it.get("project")) for it in items)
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
            proj = it.get("project")
            prefix = f"[{os.path.basename(proj)}] " if proj else ""
            title = f"{idx + 1}. {prefix}{it['preview']}"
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
            rumps.notification(
                "Lorikeet", "Service not reachable", "Try: lorikeet restart"
            )

    def refresh(self, _):
        if not self._app_activated and getattr(self, "_nsapp", None) is not None:
            self._ensure_accessory_app()
        try:
            s = call("settings_get")
            q = call("queue")
            hist = call("history")
        except Exception:
            self.set_icon("off")
            self.set_badge(0)
            self.status.title = "Service not running"
            return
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
        self._refresh_recent_menu(hist.get("items", []))
        refresh_settings_window()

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
                    "Lorikeet",
                    "Permission needed for Speak selection",
                    "Enable Lorikeet in System Settings → Privacy & Security → Device Control and Data Access (or Accessibility).",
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

    def set_selection_interrupt(self, enabled: bool):
        self.selection_interrupt = bool(enabled)
        save_selection_interrupt(self.selection_interrupt)
        refresh_settings_window()

    def set_mode_key(self, key: str):
        self.post("settings_set", mode=key)
        self.refresh(None)

    def set_cjk_mode_key(self, key: str):
        self.post("settings_set", cjk_mode=key)
        self.refresh(None)

    def set_cjk_han_default_key(self, key: str):
        self.post("settings_set", cjk_han_default=key)
        self.refresh(None)

    def set_speed_value(self, speed: float):
        clamped = max(MIN_SPEED, min(MAX_SPEED, round(float(speed), 2)))
        self.post("settings_set", speed=clamped)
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

    def preview_voice(self):
        self.post("speak", text="This is how I sound.", force=True)

    def preview_voice_name(self, voice: str):
        self.post("speak", text="This is how I sound.", voice=voice, force=True)

    def set_voice_name(self, voice: str):
        self.post("settings_set", voice=voice)
        self.preview_voice()
        self.refresh(None)

    def set_project_voice_auto(self, enabled: bool):
        self.post("settings_set", project_voice_auto=bool(enabled))
        self.refresh(None)

    def set_project_voice(self, path: str, voice: str | None):
        self.post("settings_set", voice_projects={path: voice})
        if voice:
            self.preview_voice_name(voice)
        self.refresh(None)

    def remove_project_voice(self, path: str):
        self.post(
            "settings_set",
            voice_projects={path: None},
            auto_project_voices={path: None},
        )
        self.refresh(None)

    def reset_auto_project_voices(self):
        self.post("settings_set", clear_auto_project_voices=True)
        self.refresh(None)

    def install_ja_dict(self):
        if self._cjk_installing:
            return
        self._cjk_installing = True
        self._cjk_install_status = "Starting…"
        refresh_settings_window()

        def _worker():
            def _progress(msg: str):
                self._cjk_install_status = msg
                AppHelper.callAfter(refresh_settings_window)

            try:
                install_japanese_dict(on_progress=_progress)
                self.post("reload_cjk")
                AppHelper.callAfter(
                    rumps.notification,
                    "Lorikeet",
                    "Japanese dictionary installed",
                    "Native Japanese & Mandarin speech is ready.",
                )
            except Exception as exc:
                log.exception("Japanese dictionary install failed")
                AppHelper.callAfter(
                    rumps.notification,
                    "Lorikeet",
                    "Japanese dictionary install failed",
                    str(exc),
                )
            finally:
                self._cjk_installing = False
                self._cjk_install_status = ""
                AppHelper.callAfter(refresh_settings_window)

        threading.Thread(target=_worker, daemon=True).start()

    def _cleanup_server(self):
        if self.server_manager is not None:
            self.server_manager.stop()

    def _handle_sigterm(self, _signum, _frame):
        self._cleanup_server()
        rumps.quit_application()

    def install_plugin(self, _):
        src = get_plugin_source_dir()
        if src is None:
            rumps.notification(
                "Lorikeet",
                "Plugin template not found",
                "Could not locate deploy/plugin inside the bundle.",
            )
            return
        try:
            if self.embedded:
                res = get_resources_dir()
                app_dir = (
                    res / "app" if res is not None else self.server_manager.app_dir
                )
                py_exe = (
                    str(res / "venv" / "bin" / "python3")
                    if res is not None
                    else self.server_manager.python_executable
                )
                install_antigravity_plugin(
                    src,
                    python_executable=py_exe,
                    app_dir=app_dir,
                )
            else:
                install_antigravity_plugin(src)
            rumps.notification(
                "Lorikeet",
                "Antigravity plugin installed",
                "Installed into ~/.gemini/config/plugins/lorikeet/",
            )
        except Exception as exc:
            log.exception("Failed to install Antigravity plugin")
            rumps.notification("Lorikeet", "Plugin install failed", str(exc))

    def reveal_chrome_extension(self, _):
        import webbrowser

        url = "https://github.com/jayrinaldime/lorikeet/releases/latest"
        ext_dir = get_chrome_extension_dir() if not self.embedded else None
        if ext_dir is not None:
            subprocess.Popen(["open", str(ext_dir)])
            return
        webbrowser.open(url)

    def copy_api_token(self, _):
        try:
            token = ensure_api_token()
            subprocess.run(["pbcopy"], input=token.encode("utf-8"), check=True)
            rumps.notification(
                "Lorikeet",
                "API token copied",
                "Paste it into the Lorikeet Reader Chrome extension.",
            )
        except Exception as exc:
            log.exception("Failed to copy API token")
            rumps.notification("Lorikeet", "Could not copy token", str(exc))

    def rotate_token(self, _):
        try:
            rotate_api_token()
            refresh_settings_window()
            rumps.notification(
                "Lorikeet",
                "API token rotated",
                "Restart the service to apply the new token.",
            )
        except Exception as exc:
            log.exception("Failed to rotate API token")
            rumps.notification("Lorikeet", "Could not rotate token", str(exc))

    def set_login_item(self, enabled: bool):
        try:
            set_login_item_enabled(bool(enabled), executable_path=get_app_executable())
            refresh_settings_window()
        except Exception as exc:
            log.exception("Failed to update Launch at Login")
            rumps.notification("Lorikeet", "Launch at Login failed", str(exc))

    def toggle_login_item(self, _):
        self.set_login_item(not is_login_item_enabled())

    def restart(self, _):
        if self.server_manager is not None:
            threading.Thread(target=self.server_manager.restart, daemon=True).start()
            self.status.title = "Restarting…"
            return
        subprocess.Popen(
            [
                "/bin/launchctl",
                "kickstart",
                "-k",
                f"gui/{os.getuid()}/com.user.lorikeet-tts",
            ]
        )

    def quit_app(self, _):
        self._cleanup_server()
        rumps.quit_application()


if __name__ == "__main__":
    configure_logging()
    LorikeetBar().run()
