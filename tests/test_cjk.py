import json

import numpy as np
import pytest

from kokoro_voice import server
from kokoro_voice.models import settings as settings_model
from kokoro_voice.models.text_processing import segment_by_script, strip_cjk


@pytest.fixture
def isolated_cjk(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(server, "SETTINGS_PATH", path)
    server._unavailable_langs.clear()
    server._warned_cjk_langs.clear()
    server.state["pipelines"].clear()
    server.clear_all()
    server.history.clear()
    yield path
    server._unavailable_langs.clear()
    server._warned_cjk_langs.clear()
    server.state["pipelines"].clear()
    server.clear_all()
    server.history.clear()


# ---------- Story 18.01: voices & settings ----------


def test_voices_include_japanese_and_mandarin():
    assert "Japanese (female)" in settings_model.VOICES
    assert "Japanese (male)" in settings_model.VOICES
    assert "Mandarin Chinese (female)" in settings_model.VOICES
    assert "Mandarin Chinese (male)" in settings_model.VOICES

    for voice in ("jf_alpha", "jm_kumo", "zf_xiaobei", "zm_yunxi"):
        assert voice in settings_model.ALL_VOICES
        assert settings_model.resolve_voice({"voice": voice}, {}) == voice


def test_defaults_and_resolve_lang_voice():
    assert settings_model.DEFAULTS["cjk_mode"] == "auto"
    assert settings_model.DEFAULTS["cjk_han_default"] == "ja"
    assert settings_model.DEFAULTS["ja_voice"] in settings_model.JA_VOICES
    assert settings_model.DEFAULTS["zh_voice"] in settings_model.ZH_VOICES

    s = {
        **settings_model.DEFAULTS,
        "ja_voice": "jm_kumo",
        "zh_voice": "zm_yunxi",
    }
    assert settings_model.resolve_lang_voice("default", "af_heart", s) == "af_heart"
    assert settings_model.resolve_lang_voice("ja", "af_heart", s) == "jm_kumo"
    assert settings_model.resolve_lang_voice("zh", "af_heart", s) == "zm_yunxi"
    # If the caller already selected a Japanese voice, keep it for Japanese runs.
    assert settings_model.resolve_lang_voice("ja", "jf_nezumi", s) == "jf_nezumi"


def test_settings_set_and_get_persist_cjk_options(isolated_cjk):
    res = server.dispatch(
        json.dumps(
            {
                "cmd": "settings_set",
                "cjk_mode": "skip",
                "cjk_han_default": "zh",
                "ja_voice": "jm_kumo",
                "zh_voice": "zm_yunxi",
            }
        ).encode()
    )
    assert res["ok"] is True
    assert res["cjk_mode"] == "skip"
    assert res["cjk_han_default"] == "zh"
    assert res["ja_voice"] == "jm_kumo"
    assert res["zh_voice"] == "zm_yunxi"

    # Invalid values are ignored
    bad = server.dispatch(
        json.dumps(
            {
                "cmd": "settings_set",
                "cjk_mode": "invalid",
                "cjk_han_default": "ko",
                "ja_voice": "af_heart",
                "zh_voice": "jf_alpha",
            }
        ).encode()
    )
    assert bad["ok"] is True
    assert bad["cjk_mode"] == "skip"
    assert bad["cjk_han_default"] == "zh"
    assert bad["ja_voice"] == "jm_kumo"
    assert bad["zh_voice"] == "zm_yunxi"

    got = server.dispatch(b'{"cmd": "settings_get"}')
    assert got["cjk_mode"] == "skip"
    assert got["cjk_han_default"] == "zh"
    assert "Japanese (female)" in got["voices"]
    assert "Mandarin Chinese (male)" in got["voices"]


# ---------- Story 18.02: script segmentation & strip_cjk ----------


def test_segment_by_script_english_and_empty():
    assert segment_by_script("") == []
    text = "Hello world! This is pure English, with numbers 123."
    assert segment_by_script(text) == [("default", text)]


@pytest.mark.parametrize(
    ("text", "han_default", "expected"),
    [
        ("こんにちは", "zh", [("ja", "こんにちは")]),
        ("今日は東京に行きます。", "zh", [("ja", "今日は東京に行きます。")]),
        ("你好世界", "zh", [("zh", "你好世界")]),
        ("東京", "ja", [("ja", "東京")]),
        (
            "Simu Liu (刘思慕) is an actor.",
            "zh",
            [
                ("default", "Simu Liu ("),
                ("zh", "刘思慕"),
                ("default", ") is an actor."),
            ],
        ),
        (
            "I love ラーメン and 寿司 too!",
            "ja",
            [
                ("default", "I love "),
                ("ja", "ラーメン"),
                ("default", " and "),
                ("ja", "寿司"),
                ("default", " too!"),
            ],
        ),
        (
            "In China they say 你好 (hello) and in Japan こんにちは (hello).",
            "zh",
            [
                ("default", "In China they say "),
                ("zh", "你好"),
                ("default", " (hello) and in Japan "),
                ("ja", "こんにちは"),
                ("default", " (hello)."),
            ],
        ),
    ],
)
def test_segment_by_script_mixed(text, han_default, expected):
    assert segment_by_script(text, han_default=han_default) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Hello, world!", "Hello, world!"),
        ("你好世界", ""),
        ("こんにちは、世界！", ""),
        ("（日本語）", ""),
        ("Simu Liu (刘思慕) is an actor.", "Simu Liu is an actor."),
        ("Wait, what? (中文) Really!", "Wait, what? Really!"),
        ("He said 你好, then left.", "He said, then left."),
        ("Look at this [日本語] link.", "Look at this link."),
        ("First part, 你好.", "First part."),
        ("こんにちは, hello there.", "hello there."),
    ],
)
def test_strip_cjk(raw, expected):
    assert strip_cjk(raw) == expected


# ---------- Story 18.03: pipeline routing & fallback ----------


def test_synthesize_chunk_auto_routes_pipelines_and_concatenates(
    isolated_cjk, monkeypatch
):
    calls = []

    def fake_get_pipeline(voice):
        def _run(text, voice=None, speed=1.0, split_pattern=None):
            calls.append((voice, text))
            yield (None, None, np.ones(10, dtype=np.float32))

        return _run

    monkeypatch.setattr(server, "get_pipeline", fake_get_pipeline)

    settings = {
        **settings_model.DEFAULTS,
        "cjk_mode": "auto",
        "cjk_han_default": "zh",
        "ja_voice": "jf_alpha",
        "zh_voice": "zf_xiaobei",
    }
    parts = server.synthesize_chunk(
        "Hello 你好 and こんにちは!", "af_heart", 1.0, settings=settings
    )
    assert len(parts) == 5
    assert calls == [
        ("af_heart", "Hello "),
        ("zf_xiaobei", "你好"),
        ("af_heart", " and "),
        ("jf_alpha", "こんにちは"),
        ("af_heart", "!"),
    ]


def test_synthesize_chunk_skip_never_calls_cjk_pipeline(isolated_cjk, monkeypatch):
    calls = []

    def fake_get_pipeline(voice):
        assert voice[0] not in ("j", "z"), f"Unexpected CJK voice {voice}"

        def _run(text, voice=None, speed=1.0, split_pattern=None):
            calls.append((voice, text))
            yield (None, None, np.ones(10, dtype=np.float32))

        return _run

    monkeypatch.setattr(server, "get_pipeline", fake_get_pipeline)

    settings = {**settings_model.DEFAULTS, "cjk_mode": "skip"}
    parts = server.synthesize_chunk(
        "Simu Liu (刘思慕) is an actor.", "af_heart", 1.0, settings=settings
    )
    assert len(parts) == 1
    assert calls == [("af_heart", "Simu Liu is an actor.")]

    # CJK-only input returns empty list without calling pipeline
    calls.clear()
    assert server.synthesize_chunk("你好世界", "af_heart", 1.0, settings=settings) == []
    assert calls == []


def test_enqueue_skip_mode_drops_cjk_only_text(isolated_cjk):
    server.save_settings({**settings_model.DEFAULTS, "cjk_mode": "skip"})
    assert server.enqueue("こんにちは、世界！", "af_heart", 1.0) == 0
    assert len(server.pending) == 0


def test_missing_cjk_deps_warn_once_and_speak_placeholder(
    isolated_cjk, monkeypatch, capsys
):
    calls = []

    def fake_get_pipeline(voice):
        if voice[0] == "j":
            raise ImportError("No module named 'fugashi'")
        if voice[0] == "z":
            raise ModuleNotFoundError("No module named 'pypinyin'")

        def _run(text, voice=None, speed=1.0, split_pattern=None):
            calls.append((voice, text))
            yield (None, None, np.ones(5, dtype=np.float32))

        return _run

    monkeypatch.setattr(server, "get_pipeline", fake_get_pipeline)

    settings = {
        **settings_model.DEFAULTS,
        "cjk_mode": "auto",
        "cjk_han_default": "zh",
    }
    # First call triggers warnings and speaks placeholders once per span
    parts = server.synthesize_chunk(
        "A 你好 B こんにちは C 你好", "af_heart", 1.0, settings=settings
    )
    assert len(parts) == 6
    assert calls == [
        ("af_heart", "A "),
        ("af_heart", "Chinese text"),
        ("af_heart", " B "),
        ("af_heart", "Japanese text"),
        ("af_heart", " C "),
        ("af_heart", "Chinese text"),
    ]

    out = capsys.readouterr().out
    assert out.count("CJK pipeline 'z' unavailable") == 1
    assert out.count("CJK pipeline 'j' unavailable") == 1

    # Second call reuses cached unavailable flags without warning again
    calls.clear()
    server.synthesize_chunk("こんにちは", "af_heart", 1.0, settings=settings)
    assert calls == [("af_heart", "Japanese text")]
    assert capsys.readouterr().out == ""


# ---------- Story 18.04: menubar constants ----------


def test_menubar_cjk_constants():
    from kokoro_voice.controllers import menubar

    assert set(menubar.CJK_MODES.keys()) == {"auto", "skip"}
    assert set(menubar.CJK_HAN_DEFAULTS.keys()) == {"ja", "zh"}
