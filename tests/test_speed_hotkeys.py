import pytest

from kokoro_voice import menubar
from kokoro_voice.controllers import hotkeys


class TestStepSpeed:
    def test_steps_up_and_down(self):
        assert menubar.step_speed(1.0, 0.25) == 1.25
        assert menubar.step_speed(1.25, 0.25) == 1.5
        assert menubar.step_speed(1.5, -0.25) == 1.25
        assert menubar.step_speed(1.0, -0.25) == 0.75

    def test_clamps_to_min_and_max(self):
        assert menubar.step_speed(0.25, -0.25) == 0.25
        assert menubar.step_speed(0.35, -0.25) == 0.25
        assert menubar.step_speed(3.0, 0.25) == 3.0
        assert menubar.step_speed(2.9, 0.25) == 3.0

    def test_handles_float_drift_and_custom_bounds(self):
        assert menubar.step_speed(0.1 + 0.2, 0.1) == 0.4
        assert menubar.step_speed(1.1, 0.25) == 1.35
        assert menubar.step_speed(1.0, 0.3, min_s=0.8, max_s=1.2) == 1.2
        assert menubar.step_speed(1.0, -0.3, min_s=0.8, max_s=1.2) == 0.8

    def test_default_hotkeys_parse_and_format(self):
        assert hotkeys.parse_hotkey(hotkeys.DEFAULT_HOTKEYS["speed_up"])
        assert hotkeys.parse_hotkey(hotkeys.DEFAULT_HOTKEYS["speed_down"])
        assert hotkeys.format_hotkey(hotkeys.DEFAULT_HOTKEYS["speed_up"]) == "⌃⌥="
        assert hotkeys.format_hotkey(hotkeys.DEFAULT_HOTKEYS["speed_down"]) == "⌃⌥-"

    @pytest.mark.parametrize(
        "current,delta,expected",
        [
            (1.0, 0.0, 1.0),
            (2.75, 0.25, 3.0),
            (0.5, -0.25, 0.25),
        ],
    )
    def test_boundary_cases(self, current, delta, expected):
        assert menubar.step_speed(current, delta) == expected
