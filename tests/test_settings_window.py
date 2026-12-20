"""Unit tests for the native Settings window helpers and refactored menu bar."""

from unittest.mock import MagicMock, patch

from kokoro_voice import menubar
from kokoro_voice.models import pronunciations
from kokoro_voice.views.settings_window import (
    flatten_voice_groups,
    format_auto_mute_status,
    format_pronunciation_entry,
    format_speed_label,
)


def test_flatten_voice_groups_skips_empty_and_adds_headers():
    groups = {
        "American Female": ["af_heart", "af_bella"],
        "Empty Group": [],
        "British Male": ["bm_george"],
    }
    result = flatten_voice_groups(groups)
    assert result == [
        (None, "American Female"),
        ("af_heart", "  af_heart"),
        ("af_bella", "  af_bella"),
        (None, "British Male"),
        ("bm_george", "  bm_george"),
    ]


def test_format_speed_label():
    assert format_speed_label(0.25) == "0.25×"
    assert format_speed_label(0.5) == "0.5×"
    assert format_speed_label(0.75) == "0.75×"
    assert format_speed_label(1.0) == "1×"
    assert format_speed_label(1.25) == "1.25×"
    assert format_speed_label(1.5) == "1.5×"
    assert format_speed_label(2.0) == "2×"
    assert format_speed_label(2.5) == "2.5×"
    assert format_speed_label(3.0) == "3×"


def test_speed_presets_and_bounds():
    assert menubar.MIN_SPEED == 0.25
    assert menubar.MAX_SPEED == 3.0
    assert menubar.SPEEDS == [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]


def test_format_auto_mute_status():
    assert format_auto_mute_status([]) == "Not currently auto-muted."
    assert format_auto_mute_status(None) == "Not currently auto-muted."
    assert (
        format_auto_mute_status(["screen_lock", "mic"])
        == "Currently auto-muted (screen_lock, mic)."
    )


def test_format_pronunciation_entry():
    assert format_pronunciation_entry("kubectl", "cube c t l") == "kubectl → cube c t l"
    assert format_pronunciation_entry("Kokoro", None) == "Kokoro"


def _make_stub_bar():
    bar = menubar.KokoroBar.__new__(menubar.KokoroBar)
    bar.icon_name = menubar.DEFAULT_ICON
    bar.selection_interrupt = True
    bar._active_hotkeys = {"stop": "ctrl+opt+s", "mute": "ctrl+opt+m"}
    bar.hotkey_config = {"stop": "ctrl+opt+s", "mute": "ctrl+opt+m"}
    bar.auto_mute_prefs = {"screen_lock": False, "mic": True, "focus": False}
    bar.settings = {
        "mode": "summary",
        "voice": "af_heart",
        "voices": {"American Female": ["af_heart"]},
        "speed": 1.25,
        "auto_muted_reasons": ["mic"],
    }
    bar.post = MagicMock(return_value={"ok": True})
    bar.refresh = MagicMock()
    bar._register_hotkeys = MagicMock()
    bar._sync_auto_mute_watchers = MagicMock()
    bar._on_context_mute = MagicMock()
    return bar


def test_settings_state_snapshot(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text(
        "kubectl: cube c t l\nrules:\n  citations: true\n", encoding="utf-8"
    )
    bar = _make_stub_bar()
    with patch.object(pronunciations, "DEFAULT_DICT_PATH", dict_file):
        state = bar._settings_state()
    assert state["mode"] == "summary"
    assert state["voice"] == "af_heart"
    assert state["voices"] == {"American Female": ["af_heart"]}
    assert state["speed"] == 1.25
    assert state["icon_name"] == menubar.DEFAULT_ICON
    assert state["selection_interrupt"] is True
    assert state["hotkeys"] == {"stop": "ctrl+opt+s", "mute": "ctrl+opt+m"}
    assert state["auto_mute_prefs"] == {
        "screen_lock": False,
        "mic": True,
        "focus": False,
    }
    assert state["auto_muted_reasons"] == ["mic"]
    assert state["pronunciations"] == [("kubectl", "cube c t l", True)]
    assert state["pronunciation_rules"]["citations"] is True
    assert isinstance(state["login_item_enabled"], bool)


def test_menubar_setters_delegate_and_persist(tmp_path):
    prefs = tmp_path / "menubar.json"
    bar = _make_stub_bar()

    with (
        patch.object(menubar, "PREFS", prefs),
        patch.object(menubar, "refresh_settings_window") as mock_refresh_win,
    ):
        bar.set_mode_key("full")
        bar.post.assert_called_with("settings_set", mode="full")

        bar.set_speed_value(9.9)
        bar.post.assert_called_with("settings_set", speed=menubar.MAX_SPEED)

        bar.set_speed_value(0.1)
        bar.post.assert_called_with("settings_set", speed=menubar.MIN_SPEED)

        bar.set_voice_name("af_bella")
        bar.post.assert_any_call("settings_set", voice="af_bella")
        bar.post.assert_any_call("speak", text="This is how I sound.", force=True)

        bar.set_icon_choice("waveform")
        assert bar.icon_name == "waveform"
        assert menubar.load_icon_choice() == "waveform"

        bar.set_selection_interrupt(False)
        assert bar.selection_interrupt is False
        assert menubar.load_selection_interrupt() is False

        bar.clear_hotkey("stop")
        assert bar.hotkey_config["stop"] == ""
        bar._register_hotkeys.assert_called_once()

        bar.set_auto_mute("mic", False)
        assert bar.auto_mute_prefs["mic"] is False
        bar._on_context_mute.assert_called_once_with("mic", False)
        bar._sync_auto_mute_watchers.assert_called_once()

        dict_file = tmp_path / "pronunciations.yaml"
        with patch.object(pronunciations, "DEFAULT_DICT_PATH", dict_file):
            bar.set_pronunciation_rule("citations", True)
            bar.upsert_pronunciation("kubectl", "cube c t l")
            bar.toggle_pronunciation("kubectl", False)
            entries, rules = pronunciations.list_entries(dict_file)
            assert rules["citations"] is True
            assert entries == [("kubectl", "cube c t l", False)]
            bar.remove_pronunciation("kubectl")
            entries, _ = pronunciations.list_entries(dict_file)
            assert entries == []

        bar.preview_text("  Hello kubectl  ")
        bar.post.assert_called_with("speak", text="Hello kubectl", force=True)
        bar.post.reset_mock()
        bar.preview_text("   ")
        bar.post.assert_not_called()

        assert mock_refresh_win.call_count >= 2


def test_menubar_has_settings_item_without_legacy_submenus():
    with (
        patch.object(menubar, "HotkeyManager") as mock_hm,
        patch.object(menubar, "ScreenLockWatcher"),
        patch.object(menubar, "PollingWatcher"),
        patch.object(menubar.rumps, "Timer"),
        patch.object(menubar.KokoroBar, "refresh"),
        patch.object(menubar, "load_hotkeys", return_value={"stop": "ctrl+opt+s"}),
        patch.object(menubar, "load_auto_mute_prefs", return_value={}),
        patch.object(menubar, "load_icon_choice", return_value=menubar.DEFAULT_ICON),
        patch.object(menubar, "load_selection_interrupt", return_value=True),
    ):
        mock_hm.return_value.register.return_value = True
        bar = menubar.KokoroBar()
        titles = [item.title for item in bar.menu.values() if hasattr(item, "title")]
        assert "Settings…" in titles
        for moved in (
            "What to speak",
            "Speed",
            "Voice",
            "Menu bar icon",
            "Hotkeys",
            "Auto-mute",
            "Integrations",
            "Launch at Login",
        ):
            assert moved not in titles
