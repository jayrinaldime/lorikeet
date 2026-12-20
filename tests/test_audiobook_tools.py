from __future__ import annotations

from pathlib import Path

import audiobook_base
import epub2audio
import pdf2audio
import pytest


def test_shared_models_and_reexports():
    assert epub2audio.Chapter is audiobook_base.Chapter
    assert pdf2audio.Chapter is audiobook_base.Chapter
    assert epub2audio.BookData is audiobook_base.BookData
    assert pdf2audio.BookData is audiobook_base.BookData

    epub_ch = audiobook_base.Chapter(
        index=1, title="Intro", paragraphs=["Hello world."], href="ch1.xhtml"
    )
    assert epub_ch.word_count == 2
    assert epub_ch.page_label == ""

    pdf_ch = audiobook_base.Chapter(
        index=2,
        title="Body",
        paragraphs=["One two three"],
        start_page=3,
        end_page=5,
    )
    assert pdf_ch.page_label == "pp.3-5"

    single_page_ch = audiobook_base.Chapter(
        index=3, title="Note", paragraphs=["Hi"], start_page=7, end_page=7
    )
    assert single_page_ch.page_label == "p.7"


def test_normalize_tts_text_and_clean_text():
    raw = "soft\xadhyphen\u200b — test…   ok"
    assert audiobook_base.normalize_tts_text(raw) == "softhyphen, test... ok"
    assert epub2audio._clean_text("a\xa0b — c") == "a b, c"
    assert pdf2audio._clean_text("\ufb01le break-\ning\nline") == "file breaking line"


def test_parse_selection_and_chapter_selection():
    assert audiobook_base.parse_selection("1-3,5,8-", 10) == [
        (1, 3),
        (5, 5),
        (8, 10),
    ]
    assert audiobook_base.parse_chapter_selection("1-2,4", 5) == {1, 2, 4}
    with pytest.raises(ValueError):
        audiobook_base.parse_selection("0-2", 5)
    with pytest.raises(ValueError):
        audiobook_base.parse_chapter_selection("6", 5)


def test_split_into_chunks_and_sanitize_filename():
    long_text = " ".join(["This is a sentence."] * 40)
    chunks = audiobook_base.split_into_chunks(long_text, max_len=120)
    assert len(chunks) > 1
    assert all(len(c) <= 120 for c in chunks)

    assert audiobook_base.sanitize_filename('Ch 1: Hello/World?* "Now"') == (
        "Ch 1 HelloWorld Now"
    )
    assert audiobook_base.sanitize_filename("   ...  ") == "Untitled"


def test_format_duration():
    assert audiobook_base.format_duration(65) == "1m 05s"
    assert audiobook_base.format_duration(3661) == "1h 01m 01s"


def test_run_conversion_list_voices(capsys):
    rc = epub2audio.main(["--list-voices"])
    assert rc == 0
    assert "af_heart" in capsys.readouterr().out

    rc = pdf2audio.main(["--list-voices"])
    assert rc == 0
    assert "bm_george" in capsys.readouterr().out


def test_run_conversion_list_chapters_and_missing_file(
    tmp_path: Path, capsys, monkeypatch
):
    missing = tmp_path / "missing.epub"
    assert epub2audio.main([str(missing)]) == 1
    assert "EPUB file not found" in capsys.readouterr().err

    dummy = tmp_path / "book.pdf"
    dummy.write_bytes(b"%PDF-1.4")
    fake_book = audiobook_base.BookData(
        title="Sample PDF",
        author="Author",
        total_pages=10,
        chapters=[
            audiobook_base.Chapter(
                index=1,
                title="Chapter One",
                paragraphs=["Hello world from page one."],
                start_page=1,
                end_page=10,
            )
        ],
    )
    monkeypatch.setattr(pdf2audio, "parse_pdf", lambda **kwargs: fake_book)
    assert pdf2audio.main([str(dummy), "--list-chapters"]) == 0
    out = capsys.readouterr().out
    assert "Pages:    10" in out
    assert "Chapter One" in out
    assert "pp.1-10" in out


def test_pdf_parser_specific_arg_validation():
    assert pdf2audio.main(["book.pdf", "--pages-per-chapter", "0"]) == 1
    assert pdf2audio.main(["book.pdf", "--toc-level", "0"]) == 1


def test_run_conversion_orchestrates_pronunciations_and_skips_existing(
    tmp_path: Path, monkeypatch
):
    dummy = tmp_path / "book.epub"
    dummy.write_bytes(b"epub")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    existing_mp3 = out_dir / "01 - Intro.mp3"
    existing_mp3.write_bytes(b"fake-mp3-data")

    fake_book = audiobook_base.BookData(
        title="Demo",
        author="Writer",
        chapters=[
            audiobook_base.Chapter(
                index=1,
                title="Intro",
                paragraphs=["Using kubectl today."],
                href="ch1.xhtml",
            )
        ],
    )
    custom_dict = tmp_path / "dict.yaml"
    custom_dict.write_text("kubectl: cube control\n", encoding="utf-8")

    monkeypatch.setattr(
        epub2audio, "parse_epub", lambda path, extract_visuals: fake_book
    )
    monkeypatch.setattr(
        audiobook_base.runner.shutil, "which", lambda name: "/usr/bin/ffmpeg"
    )

    rc = epub2audio.main(
        [
            str(dummy),
            "-o",
            str(out_dir),
            "--pronunciations",
            str(custom_dict),
            "--no-companion-pdf",
        ]
    )
    assert rc == 0
    assert fake_book.chapters[0].paragraphs == ["Using cube control today."]
