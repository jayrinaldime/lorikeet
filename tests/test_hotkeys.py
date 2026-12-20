import ctypes
import json

import pytest

from kokoro_voice.controllers.hotkeys import (
    _HOTKEY_SIGNATURE,
    CMD_KEY,
    CONTROL_KEY,
    DEFAULT_HOTKEYS,
    KEY_CODES,
    NS_COMMAND_FLAG,
    NS_CONTROL_FLAG,
    NS_OPTION_FLAG,
    NS_SHIFT_FLAG,
    OPTION_KEY,
    SHIFT_KEY,
    HotkeyManager,
    _EventHotKeyID,
    combo_from_keycode,
    combo_from_nsevent_flags,
    format_hotkey,
    load_hotkeys,
    nsflags_to_carbon_modifiers,
    parse_hotkey,
    save_hotkey,
)


class TestParseHotkey:
    def test_valid_letters_and_modifiers(self):
        assert parse_hotkey("ctrl+opt+s") == (KEY_CODES["s"], CONTROL_KEY | OPTION_KEY)
        assert parse_hotkey("cmd+shift+k") == (KEY_CODES["k"], CMD_KEY | SHIFT_KEY)

    def test_case_insensitive_and_whitespace(self):
        assert parse_hotkey("  Ctrl + Alt + M  ") == (
            KEY_CODES["m"],
            CONTROL_KEY | OPTION_KEY,
        )
        assert parse_hotkey("COMMAND+Option+Shift+Control+a") == (
            KEY_CODES["a"],
            CMD_KEY | OPTION_KEY | SHIFT_KEY | CONTROL_KEY,
        )

    def test_modifier_aliases(self):
        assert parse_hotkey("alt+x") == parse_hotkey("option+x")
        assert parse_hotkey("opt+x") == parse_hotkey("option+x")
        assert parse_hotkey("control+x") == parse_hotkey("ctrl+x")
        assert parse_hotkey("command+x") == parse_hotkey("cmd+x")

    def test_digits_punctuation_and_special_keys(self):
        assert parse_hotkey("cmd+1") == (KEY_CODES["1"], CMD_KEY)
        assert parse_hotkey("ctrl+space") == (KEY_CODES["space"], CONTROL_KEY)
        assert parse_hotkey("opt+/") == (KEY_CODES["/"], OPTION_KEY)
        assert parse_hotkey("ctrl+return") == (KEY_CODES["return"], CONTROL_KEY)
        assert parse_hotkey("f5") == (KEY_CODES["f5"], 0)
        assert parse_hotkey("cmd+f12") == (KEY_CODES["f12"], CMD_KEY)

    @pytest.mark.parametrize(
        "combo",
        [
            "",
            "   ",
            None,
            123,
            "ctrl++s",
            "+ctrl+s",
            "ctrl+s+",
            "ctrl+control+s",
            "opt+alt+s",
            "ctrl+a+b",
            "ctrl+opt",
            "s",
            "ctrl+unknownkey",
            "superduper+s",
        ],
    )
    def test_invalid_combos_raise_value_error(self, combo):
        with pytest.raises(ValueError):
            parse_hotkey(combo)


class TestFormatHotkey:
    def test_standard_mac_order(self):
        assert format_hotkey("ctrl+opt+s") == "⌃⌥S"
        assert format_hotkey("cmd+shift+alt+ctrl+m") == "⌃⌥⇧⌘M"
        assert format_hotkey("ctrl+space") == "⌃Space"
        assert format_hotkey("cmd+escape") == "⌘Esc"
        assert format_hotkey("f8") == "F8"

    def test_invalid_or_empty_returns_empty_string(self):
        assert format_hotkey("") == ""
        assert format_hotkey("bad+combo") == ""


class TestLoadHotkeys:
    def test_missing_file_returns_defaults(self, tmp_path):
        assert load_hotkeys(tmp_path / "missing.json") == DEFAULT_HOTKEYS

    def test_invalid_json_returns_defaults(self, tmp_path):
        prefs = tmp_path / "menubar.json"
        prefs.write_text("{not valid json")
        assert load_hotkeys(prefs) == DEFAULT_HOTKEYS

    def test_missing_hotkeys_key_preserves_defaults(self, tmp_path):
        prefs = tmp_path / "menubar.json"
        prefs.write_text(json.dumps({"icon": "waveform"}))
        assert load_hotkeys(prefs) == DEFAULT_HOTKEYS

    def test_partial_override_and_disable(self, tmp_path):
        prefs = tmp_path / "menubar.json"
        prefs.write_text(
            json.dumps(
                {
                    "icon": "waveform",
                    "hotkeys": {
                        "stop": "cmd+shift+s",
                        "mute": None,
                        "extra": "ctrl+opt+e",
                    },
                }
            )
        )
        loaded = load_hotkeys(prefs)
        assert loaded == {
            "stop": "cmd+shift+s",
            "mute": "",
            "selection": "ctrl+opt+r",
            "clipboard": "ctrl+opt+v",
            "speed_up": "ctrl+opt+=",
            "speed_down": "ctrl+opt+-",
            "extra": "ctrl+opt+e",
        }


class _FakeCarbon:
    def __init__(self, fail_combos=None):
        self.installed = 0
        self.removed = 0
        self.handler = None
        self.registered = {}  # id -> (keycode, modifiers, ref_val)
        self.unregistered = []
        self.fail_combos = set(fail_combos or [])
        self._next_ref = 100
        self.last_event_id = None

    def GetApplicationEventTarget(self):
        return 0xDEADBEEF

    def InstallEventHandler(self, target, handler, num_types, spec, user_data, out_ref):
        self.installed += 1
        self.handler = handler
        out_ref._obj.value = 0xCAFEBABE
        return 0

    def RemoveEventHandler(self, handler_ref):
        self.removed += 1
        self.handler = None
        return 0

    def RegisterEventHotKey(self, keycode, modifiers, hk_id, target, options, out_ref):
        if (keycode, modifiers) in self.fail_combos:
            return -9878  # eventHotKeyExistsErr
        self._next_ref += 1
        ref_val = self._next_ref
        self.registered[hk_id.id] = (keycode, modifiers, ref_val)
        out_ref._obj.value = ref_val
        return 0

    def UnregisterEventHotKey(self, hk_ref):
        self.unregistered.append(hk_ref)
        return 0

    def GetEventParameter(
        self,
        event_ref,
        name,
        desired_type,
        actual_type,
        buf_size,
        actual_size,
        out_data,
    ):
        if self.last_event_id is None:
            return -9870
        ctypes.memmove(out_data, ctypes.byref(self.last_event_id), buf_size)
        return 0

    def trigger(self, hk_id_num, signature=_HOTKEY_SIGNATURE):
        self.last_event_id = _EventHotKeyID(signature, hk_id_num)
        return self.handler(None, None, None)


class TestHotkeyManager:
    def test_register_dispatch_and_unregister_all(self):
        carbon = _FakeCarbon()
        mgr = HotkeyManager(carbon=carbon, dispatch_async=False)
        calls = []

        assert mgr.register("stop", "ctrl+opt+s", lambda: calls.append("stop")) is True
        assert mgr.register("mute", "ctrl+opt+m", lambda: calls.append("mute")) is True
        assert carbon.installed == 1
        assert len(carbon.registered) == 2

        stop_id, mute_id = list(carbon.registered.keys())
        assert carbon.trigger(stop_id) == 0
        assert carbon.trigger(mute_id) == 0
        assert calls == ["stop", "mute"]

        # Wrong signature is ignored
        assert carbon.trigger(stop_id, signature=0x12345678) == -9874
        assert calls == ["stop", "mute"]

        mgr.unregister_all()
        assert len(carbon.unregistered) == 2
        assert carbon.removed == 1

    def test_registration_conflict_and_invalid_combo(self):
        conflict = parse_hotkey("ctrl+opt+s")
        carbon = _FakeCarbon(fail_combos=[conflict])
        mgr = HotkeyManager(carbon=carbon, dispatch_async=False)

        assert mgr.register("stop", "ctrl+opt+s", lambda: None) is False
        assert mgr.register("bad", "not-a-key", lambda: None) is False
        assert mgr.register("empty", "", lambda: None) is False
        assert mgr.register("mute", "ctrl+opt+m", lambda: None) is True
        assert len(carbon.registered) == 1

    def test_reregister_replaces_previous_binding(self):
        carbon = _FakeCarbon()
        mgr = HotkeyManager(carbon=carbon, dispatch_async=False)

        assert mgr.register("stop", "ctrl+opt+s", lambda: None) is True
        assert mgr.register("stop", "cmd+shift+s", lambda: None) is True
        assert len(carbon.unregistered) == 1
        assert len(mgr._by_name) == 1


class TestComboFromKeycode:
    def test_round_trips_through_parse_hotkey(self):
        for combo in (
            "ctrl+opt+s",
            "ctrl+opt+m",
            "shift+cmd+k",
            "ctrl+opt+shift+cmd+space",
            "f5",
        ):
            keycode, mods = parse_hotkey(combo)
            assert combo_from_keycode(keycode, mods) == combo

    def test_canonical_names_for_aliases(self):
        assert combo_from_keycode(KEY_CODES["enter"], CMD_KEY) == "cmd+return"
        assert combo_from_keycode(KEY_CODES["esc"], CONTROL_KEY) == "ctrl+escape"
        assert combo_from_keycode(KEY_CODES["backspace"], CONTROL_KEY) == "ctrl+delete"

    def test_nsflags_conversion(self):
        flags = NS_CONTROL_FLAG | NS_OPTION_FLAG | NS_SHIFT_FLAG | NS_COMMAND_FLAG
        assert nsflags_to_carbon_modifiers(flags) == (
            CONTROL_KEY | OPTION_KEY | SHIFT_KEY | CMD_KEY
        )
        assert (
            combo_from_nsevent_flags(KEY_CODES["m"], NS_COMMAND_FLAG | NS_SHIFT_FLAG)
            == "shift+cmd+m"
        )

    def test_rejects_bare_non_function_key_and_unknown_keycode(self):
        assert combo_from_keycode(KEY_CODES["m"], 0) is None
        assert combo_from_keycode(0xFFFF, CMD_KEY) is None
        assert combo_from_keycode(KEY_CODES["f12"], 0) == "f12"


class TestSaveHotkey:
    def test_creates_file_when_missing(self, tmp_path):
        prefs = tmp_path / "menubar.json"
        save_hotkey("mute", "cmd+shift+m", prefs)
        data = json.loads(prefs.read_text())
        assert data["hotkeys"]["mute"] == "cmd+shift+m"
        assert data["hotkeys"]["stop"] == DEFAULT_HOTKEYS["stop"]

    def test_preserves_icon_and_other_hotkeys(self, tmp_path):
        prefs = tmp_path / "menubar.json"
        prefs.write_text(
            json.dumps(
                {
                    "icon": "waveform",
                    "hotkeys": {
                        "stop": "ctrl+opt+s",
                        "mute": "ctrl+opt+m",
                        "extra": "cmd+e",
                    },
                }
            )
        )
        save_hotkey("mute", "cmd+shift+m", prefs)
        data = json.loads(prefs.read_text())
        assert data["icon"] == "waveform"
        assert data["hotkeys"] == {
            "stop": "ctrl+opt+s",
            "mute": "cmd+shift+m",
            "extra": "cmd+e",
        }

    def test_recovers_from_invalid_json(self, tmp_path):
        prefs = tmp_path / "menubar.json"
        prefs.write_text("{corrupt")
        save_hotkey("stop", "", prefs)
        data = json.loads(prefs.read_text())
        assert data["hotkeys"]["stop"] == ""
        assert data["hotkeys"]["mute"] == DEFAULT_HOTKEYS["mute"]
