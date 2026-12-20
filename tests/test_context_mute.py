import json
import time

from kokoro_voice import server
from kokoro_voice.controllers import context_mute


class TestEffectiveMuteState:
    def test_manual_and_auto_mute_are_independent(self):
        state = context_mute.EffectiveMuteState(manual_muted=False)
        assert not state.is_muted
        assert state.reasons == ()

        # Adding an auto reason flips effective mute on without touching manual_muted
        assert state.set_reason("screen_lock", True) is True
        assert state.is_muted is True
        assert state.manual_muted is False
        assert state.reasons == ("screen_lock",)

        # Second reason keeps effective mute on
        assert state.set_reason("mic", True) is False
        assert state.reasons == ("mic", "screen_lock")

        # Clearing one reason stays muted while the other is active
        assert state.set_reason("screen_lock", False) is False
        assert state.is_muted is True

        # Clearing last reason unmutes when manual_muted is False
        assert state.set_reason("mic", False) is True
        assert state.is_muted is False

    def test_manual_mute_is_never_cleared_by_auto_unmute(self):
        state = context_mute.EffectiveMuteState(manual_muted=True)
        assert state.is_muted is True

        state.set_reason("screen_lock", True)
        state.set_reason("screen_lock", False)
        assert state.manual_muted is True
        assert state.is_muted is True

        state.clear_reasons()
        assert state.manual_muted is True
        assert state.is_muted is True

        # Only manual unmute clears it
        assert state.set_manual(False) is True
        assert state.is_muted is False


class TestAutoMutePrefs:
    def test_load_defaults_and_save_preserves_other_keys(self, tmp_path):
        prefs_path = tmp_path / "menubar.json"
        assert (
            context_mute.load_auto_mute_prefs(prefs_path)
            == context_mute.DEFAULT_AUTO_MUTE_PREFS
        )

        prefs_path.write_text(json.dumps({"icon": "waveform"}))
        context_mute.save_auto_mute_prefs({"mic": True, "focus": True}, prefs_path)

        saved = json.loads(prefs_path.read_text())
        assert saved["icon"] == "waveform"
        assert saved["auto_mute"] == {
            "screen_lock": True,
            "mic": True,
            "focus": True,
        }
        assert context_mute.load_auto_mute_prefs(prefs_path) == saved["auto_mute"]


class TestFocusAssertions:
    def test_parse_focus_assertions(self):
        assert context_mute.parse_focus_assertions("") is False
        assert context_mute.parse_focus_assertions("{bad") is False
        assert context_mute.parse_focus_assertions('{"data": []}') is False
        assert (
            context_mute.parse_focus_assertions(
                json.dumps({"data": [{"storeAssertionRecords": []}]})
            )
            is False
        )
        assert (
            context_mute.parse_focus_assertions(
                json.dumps(
                    {"data": [{"storeAssertionRecords": [{"assertionUUID": "abc"}]}]}
                )
            )
            is True
        )

    def test_is_focus_active_missing_file_returns_false(self, tmp_path):
        assert context_mute.is_focus_active(tmp_path / "missing.json") is False


def test_polling_watcher_reports_transitions():
    states = iter([False, False, True, True, False])
    events = []

    def check():
        return next(states, False)

    w = context_mute.PollingWatcher(check, lambda v: events.append(v), interval=0.02)
    w.start()
    time.sleep(0.18)
    w.stop()
    assert events == [False, True, False]


def test_server_auto_mute_does_not_modify_settings_json(tmp_path, monkeypatch):
    settings_path = tmp_path / "settings.json"
    monkeypatch.setattr(server, "SETTINGS_PATH", settings_path)
    cleared = []
    monkeypatch.setattr(server, "clear_all", lambda: cleared.append(True))
    server.auto_muted_reasons.clear()

    try:
        # Start manually unmuted
        server.save_settings({**server.DEFAULTS, "muted": False})

        r1 = server.dispatch(
            json.dumps(
                {"cmd": "auto_mute_set", "reason": "screen_lock", "active": True}
            ).encode()
        )
        assert r1["ok"] is True
        assert r1["auto_muted_reasons"] == ["screen_lock"]
        assert r1["effective_muted"] is True
        assert cleared == [True]
        # Persisted manual muted flag stays False
        assert server.load_settings()["muted"] is False

        # speak and reply are suppressed while auto-muted
        assert (
            server.dispatch(json.dumps({"cmd": "speak", "text": "Blocked."}).encode())[
                "status"
            ]
            == "muted"
        )
        assert (
            server.dispatch(
                json.dumps({"cmd": "reply", "text": "<speak>Blocked.</speak>"}).encode()
            )["status"]
            == "muted"
        )

        # Clearing auto-mute restores speaking without touching manual muted
        r2 = server.dispatch(
            json.dumps(
                {"cmd": "auto_mute_set", "reason": "screen_lock", "active": False}
            ).encode()
        )
        assert r2["ok"] is True
        assert r2["auto_muted_reasons"] == []
        assert r2["effective_muted"] is False
        assert server.load_settings()["muted"] is False

        # Manual mute stays intact after auto-mute clears
        server.save_settings({**server.DEFAULTS, "muted": True})
        server.dispatch(
            json.dumps(
                {"cmd": "auto_mute_set", "reason": "mic", "active": True}
            ).encode()
        )
        r3 = server.dispatch(
            json.dumps(
                {"cmd": "auto_mute_set", "reason": "mic", "active": False}
            ).encode()
        )
        assert r3["effective_muted"] is True
        assert server.load_settings()["muted"] is True
    finally:
        server.auto_muted_reasons.clear()
