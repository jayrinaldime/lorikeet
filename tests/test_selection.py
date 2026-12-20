import logging

import pytest

from kokoro_voice.controllers.selection import (
    ACCESSIBILITY_INSTRUCTIONS,
    capture_selected_text,
    read_clipboard_text,
)


class _FakePasteboard:
    def __init__(self, initial_snapshot=None, initial_text="", initial_count=10):
        self._snapshot = (
            initial_snapshot
            if initial_snapshot is not None
            else (
                [[("public.utf8-plain-text", initial_text.encode())]]
                if initial_text
                else []
            )
        )
        self._text = initial_text
        self._count = initial_count
        self.restore_calls = []
        self.raise_on_get_string = False

    def change_count(self):
        return self._count

    def get_string(self):
        if self.raise_on_get_string:
            raise RuntimeError("boom reading pasteboard")
        return self._text

    def snapshot(self):
        return list(self._snapshot)

    def restore(self, snapshot):
        self.restore_calls.append(snapshot)
        self._snapshot = list(snapshot)
        text = ""
        for item in snapshot:
            for uti, data in item:
                if uti == "public.utf8-plain-text":
                    text = data.decode()
                    break
        self._text = text
        self._count += 1

    def simulate_copy(self, new_text):
        self._text = new_text
        self._snapshot = [[("public.utf8-plain-text", new_text.encode())]]
        self._count += 1


class _FakeClock:
    def __init__(self, step=0.05):
        self.now = 0.0
        self.step = step
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, dt):
        self.sleeps.append(dt)
        self.now += max(dt, self.step)


class TestCaptureSelectedText:
    def test_captures_selection_and_restores_previous_text(self):
        pb = _FakePasteboard(initial_text="original clipboard", initial_count=5)
        clock = _FakeClock()

        text = capture_selected_text(
            pasteboard=pb,
            send_copy=lambda: pb.simulate_copy("highlighted text"),
            is_trusted=True,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        )

        assert text == "highlighted text"
        assert len(pb.restore_calls) == 1
        assert pb.get_string() == "original clipboard"

    def test_captures_after_delayed_change_count(self):
        pb = _FakePasteboard(initial_text="old", initial_count=1)
        clock = _FakeClock(step=0.02)
        polls = {"n": 0}

        def fake_change_count():
            polls["n"] += 1
            if polls["n"] == 3:
                pb.simulate_copy("delayed selection")
            return pb._count

        pb.change_count = fake_change_count

        text = capture_selected_text(
            pasteboard=pb,
            send_copy=lambda: None,
            timeout=0.2,
            poll_interval=0.015,
            is_trusted=True,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        )

        assert text == "delayed selection"
        assert len(pb.restore_calls) == 1
        assert pb.get_string() == "old"

    def test_returns_empty_silently_when_nothing_selected(self):
        pb = _FakePasteboard(initial_text="keep me", initial_count=7)
        clock = _FakeClock(step=0.05)

        text = capture_selected_text(
            pasteboard=pb,
            send_copy=lambda: None,
            timeout=0.1,
            is_trusted=True,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        )

        assert text == ""
        assert pb.restore_calls == []
        assert pb.get_string() == "keep me"

    def test_restores_non_text_clipboard_items(self):
        image_snapshot = [[("public.png", b"\x89PNG\r\n\x1a\nfake")]]
        pb = _FakePasteboard(initial_snapshot=image_snapshot, initial_count=3)
        clock = _FakeClock()

        text = capture_selected_text(
            pasteboard=pb,
            send_copy=lambda: pb.simulate_copy("copied words"),
            is_trusted=True,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        )

        assert text == "copied words"
        assert pb.restore_calls == [image_snapshot]
        assert pb._snapshot == image_snapshot

    def test_restores_clipboard_even_when_get_string_raises(self):
        pb = _FakePasteboard(initial_text="precious", initial_count=2)
        pb.raise_on_get_string = True
        clock = _FakeClock()

        with pytest.raises(RuntimeError, match="boom reading pasteboard"):
            capture_selected_text(
                pasteboard=pb,
                send_copy=lambda: pb.simulate_copy("new text"),
                is_trusted=True,
                sleep=clock.sleep,
                monotonic=clock.monotonic,
            )

        assert len(pb.restore_calls) == 1
        assert pb._snapshot == [[("public.utf8-plain-text", b"precious")]]

    def test_missing_accessibility_permission_returns_empty_and_logs(self, caplog):
        pb = _FakePasteboard(initial_text="untouched", initial_count=1)
        copy_called = False

        def fake_copy():
            nonlocal copy_called
            copy_called = True

        with caplog.at_level(logging.WARNING, logger="selection"):
            text = capture_selected_text(
                pasteboard=pb,
                send_copy=fake_copy,
                is_trusted=False,
            )

        assert text == ""
        assert copy_called is False
        assert pb.restore_calls == []
        assert ACCESSIBILITY_INSTRUCTIONS in caplog.text


class TestReadClipboardText:
    def test_returns_plain_text(self):
        pb = _FakePasteboard(initial_text="hello from clipboard")
        assert read_clipboard_text(pasteboard=pb) == "hello from clipboard"

    def test_returns_empty_for_non_text_or_empty_clipboard(self):
        empty_pb = _FakePasteboard(initial_text="")
        assert read_clipboard_text(pasteboard=empty_pb) == ""

        image_pb = _FakePasteboard(initial_snapshot=[[("public.png", b"\x89PNG")]])
        assert read_clipboard_text(pasteboard=image_pb) == ""

    def test_returns_empty_if_pasteboard_raises(self):
        pb = _FakePasteboard(initial_text="secret")
        pb.raise_on_get_string = True
        assert read_clipboard_text(pasteboard=pb) == ""
