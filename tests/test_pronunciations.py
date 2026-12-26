import logging
import os
import time
from pathlib import Path

import epub2audio
import pdf2audio
import pytest

from lorikeet import server
from lorikeet.models import pronunciations


@pytest.fixture(autouse=True)
def reset_pronunciations_cache():
    pronunciations.clear_cache()
    yield
    pronunciations.clear_cache()


# ---------- Story 04.01: YAML loader, mtime cache, per-book merge ----------


def test_loads_shorthand_and_object_entries_and_skips_disabled(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text(
        """\
# Global pronunciation dictionary
kubectl:
  say: cube c t l
  enabled: true

Kokoro:
  say: ko-ko-ro
  enabled: false

# Shorthand entry
nginx: engine x
""",
        encoding="utf-8",
    )

    entries, rules = pronunciations.load_dictionary(global_path=dict_file)
    assert entries == {"kubectl": "cube c t l", "nginx": "engine x"}
    assert "Lorikeet" not in entries
    assert rules["roman_headings"] is True
    assert rules["citations"] is False


def test_whole_word_matching_only(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text("kubectl: cube c t l\n", encoding="utf-8")

    out = pronunciations.apply_pronunciations(
        "Run kubectl apply, not mykubectl or kubectlx.",
        global_path=dict_file,
    )
    assert out == "Run cube c t l apply, not mykubectl or kubectlx."


def test_missing_yaml_behaves_as_empty_dictionary(tmp_path):
    missing = tmp_path / "does_not_exist.yaml"
    entries, rules = pronunciations.load_dictionary(global_path=missing)
    assert entries == {}
    assert rules == pronunciations.DEFAULT_RULES
    assert (
        pronunciations.apply_pronunciations("hello world", global_path=missing)
        == "hello world"
    )


def test_malformed_yaml_warns_and_keeps_previous_valid_rules(tmp_path, caplog):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text("kubectl: cube c t l\n", encoding="utf-8")
    assert (
        pronunciations.apply_pronunciations("kubectl", global_path=dict_file)
        == "cube c t l"
    )

    # Write malformed YAML with a bumped mtime
    future = time.time() + 2
    dict_file.write_text("kubectl: [unclosed\n", encoding="utf-8")
    os.utime(dict_file, (future, future))

    with caplog.at_level(logging.WARNING, logger="pronunciations"):
        result = pronunciations.apply_pronunciations("kubectl", global_path=dict_file)

    assert result == "cube c t l"
    assert any("Failed to parse" in rec.message for rec in caplog.records)


def test_malformed_yaml_without_cache_skips_cleanly(tmp_path, caplog):
    dict_file = tmp_path / "bad.yaml"
    dict_file.write_text(":\n  - [broken\n", encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger="pronunciations"):
        result = pronunciations.apply_pronunciations("kubectl", global_path=dict_file)

    assert result == "kubectl"
    assert any("Failed to parse" in rec.message for rec in caplog.records)


def test_live_mtime_reload(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text("kubectl: cube c t l\n", encoding="utf-8")
    assert (
        pronunciations.apply_pronunciations("kubectl", global_path=dict_file)
        == "cube c t l"
    )

    future = time.time() + 2
    dict_file.write_text(
        "kubectl:\n  say: cube c t l\n  enabled: false\n", encoding="utf-8"
    )
    os.utime(dict_file, (future, future))
    assert (
        pronunciations.apply_pronunciations("kubectl", global_path=dict_file)
        == "kubectl"
    )


def test_per_book_override_and_disable(tmp_path):
    global_yaml = tmp_path / "global.yaml"
    global_yaml.write_text(
        """\
kubectl:
  say: cube c t l
  enabled: true
nginx: engine x
rules:
  citations: false
""",
        encoding="utf-8",
    )
    book_yaml = tmp_path / "book.pronunciations.yaml"
    book_yaml.write_text(
        """\
kubectl:
  say: kube control
  enabled: true
nginx:
  enabled: false
rules:
  citations: true
""",
        encoding="utf-8",
    )

    entries, rules = pronunciations.load_dictionary(
        global_path=global_yaml, override_path=book_yaml
    )
    assert entries == {"kubectl": "kube control"}
    assert "nginx" not in entries
    assert rules["citations"] is True


def test_find_book_pronunciations_prefers_stem_file(tmp_path):
    book = tmp_path / "Kubernetes.epub"
    book.write_bytes(b"")
    assert pronunciations.find_book_pronunciations(book) is None

    dir_file = tmp_path / "pronunciations.yaml"
    dir_file.write_text("foo: bar\n", encoding="utf-8")
    assert pronunciations.find_book_pronunciations(book) == dir_file

    stem_file = tmp_path / "Kubernetes.pronunciations.yaml"
    stem_file.write_text("foo: baz\n", encoding="utf-8")
    assert pronunciations.find_book_pronunciations(book) == stem_file


# ---------- Story 04.02: Built-in toggleable rules ----------


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("Chapter I", "Chapter 1"),
        ("Part IV", "Part 4"),
        ("Section II", "Section 2"),
        ("Book III", "Book 3"),
        ("Act V", "Act 5"),
        ("Volume II", "Volume 2"),
        ("I think this is fine.", "I think this is fine."),
    ],
)
def test_rule_roman_headings(src, expected):
    assert (
        pronunciations.apply_pronunciations(
            src, entries={}, rules={**pronunciations.DEFAULT_RULES}
        )
        == expected
    )


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("See Fig. 3.2 for details.", "See Figure 3.2 for details."),
        ("See Tbl. 2 above.", "See Table 2 above."),
        ("By Eq. (4) we get x.", "By Equation 4 we get x."),
        ("Read Ch. 7 next.", "Read Chapter 7 next."),
        ("In Sec. 2.1 we explain.", "In Section 2.1 we explain."),
    ],
)
def test_rule_references(src, expected):
    assert (
        pronunciations.apply_pronunciations(
            src, entries={}, rules={**pronunciations.DEFAULT_RULES}
        )
        == expected
    )


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("Upgrade to v1.2.3 today.", "Upgrade to version 1 point 2 point 3 today."),
        ("Requires v2.0 or later.", "Requires version 2 point 0 or later."),
    ],
)
def test_rule_version_numbers(src, expected):
    assert (
        pronunciations.apply_pronunciations(
            src, entries={}, rules={**pronunciations.DEFAULT_RULES}
        )
        == expected
    )


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("Latency is 10–20ms.", "Latency is 10 to 20 milliseconds."),
        ("Takes 10-20 ms.", "Takes 10 to 20 milliseconds."),
        ("File size is 50MB.", "File size is 50 megabytes."),
        ("Download 5–10GB.", "Download 5 to 10 gigabytes."),
        ("Speedup is 2x faster.", "Speedup is 2x faster."),
    ],
)
def test_rule_units_and_ranges(src, expected):
    assert (
        pronunciations.apply_pronunciations(
            src, entries={}, rules={**pronunciations.DEFAULT_RULES}
        )
        == expected
    )


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("Commit a3f91c2e7b4d fixed it.", "Commit hash fixed it."),
        ("ID 550e8400-e29b-41d4-a716-446655440000 here.", "ID hash here."),
        ("Addr 0xdeadbeef123456.", "Addr hash."),
    ],
)
def test_rule_commit_hashes(src, expected):
    assert (
        pronunciations.apply_pronunciations(
            src, entries={}, rules={**pronunciations.DEFAULT_RULES}
        )
        == expected
    )


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("Open hello.txt now.", "Open hello dot t x t now."),
        ("See hello.txt.", "See hello dot t x t."),
        (
            "Check HELLO.TXT and IMG_001.JPG.",
            "Check HELLO dot t x t and IMG 001 dot j p g.",
        ),
        (
            "Fixed the line-length formatting in ProjectRepository.kt and running ktlintFormat.",
            "Fixed the line-length formatting in Project Repository dot k t and running ktlint Format.",
        ),
        (
            "Inspect HTTPServer.go and my_script.py.",
            "Inspect HTTP Server dot go and my script dot p y.",
        ),
        ("Edit src/lorikeet/main.py.", "Edit src/lorikeet/main dot p y."),
        (
            "Read README.md and package.json.",
            "Read README dot m d and package dot json.",
        ),
        ("Extract archive.tar.gz.", "Extract archive dot tar dot g z."),
        (
            "Load bundle.min.js and types.d.ts.",
            "Load bundle dot min dot j s and types dot d dot t s.",
        ),
        ("Update .gitignore and .zshrc.", "Update dot gitignore and dot z s h r c."),
        ("Check repo/.env for keys.", "Check repo/dot env for keys."),
        (
            "Export report.pdf and data.csv.",
            "Export report dot p d f and data dot c s v.",
        ),
        # False-positive guards: domains, emails, decimals, abbreviations stay intact.
        (
            "Visit example.com or docs.python.org.",
            "Visit example.com or docs.python.org.",
        ),
        ("Email user@example.md for help.", "Email user@example.md for help."),
        ("Pi is 3.14 and e.g. works.", "Pi is 3.14 and e.g. works."),
        ("Run obj.c or call self.h.", "Run obj.c or call self.h."),
    ],
)
def test_rule_filenames(src, expected):
    assert (
        pronunciations.apply_pronunciations(
            src, entries={}, rules={**pronunciations.DEFAULT_RULES}
        )
        == expected
    )


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("Run ktlintFormat now.", "Run ktlint Format now."),
        (
            "Call getUserById and parseHTMLString.",
            "Call get User By Id and parse HTML String.",
        ),
        (
            "Check my_variable_name and MAX_RETRY_COUNT.",
            "Check my variable name and MAX RETRY COUNT.",
        ),
        ("Inspect __init__ and _private_helper.", "Inspect init and private helper."),
        ("Use my_httpServer here.", "Use my http Server here."),
        # Preserve well-known mixed-case brand names, products, and symbols.
        (
            "Sync iPhone and macOS via GitHub using TypeScript.",
            "Sync iPhone and macOS via GitHub using TypeScript.",
        ),
        ("Earned a PhD studying mRNA at 50mL.", "Earned a PhD studying mRNA at 50mL."),
    ],
)
def test_rule_code_identifiers(src, expected):
    assert (
        pronunciations.apply_pronunciations(
            src, entries={}, rules={**pronunciations.DEFAULT_RULES}
        )
        == expected
    )


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("Run ktlintFormat now.", "Run ktlint Format now."),
        ("Call getUserById and parseHTMLString.", "Call get User By Id and parse HTML String."),
        ("Check my_variable_name and MAX_RETRY_COUNT.", "Check my variable name and MAX RETRY COUNT."),
        ("Inspect __init__ and _private_helper.", "Inspect init and private helper."),
        ("Use my_httpServer here.", "Use my http Server here."),
        # Preserve well-known mixed-case brand names, products, and symbols.
        (
            "Sync iPhone and macOS via GitHub using TypeScript.",
            "Sync iPhone and macOS via GitHub using TypeScript.",
        ),
        ("Earned a PhD studying mRNA at 50mL.", "Earned a PhD studying mRNA at 50mL."),
    ],
)
def test_rule_code_identifiers(src, expected):
    assert (
        pronunciations.apply_pronunciations(
            src, entries={}, rules={**pronunciations.DEFAULT_RULES}
        )
        == expected
    )


def test_rule_citations_off_by_default_and_strips_when_enabled():
    sample = "Use list [1, 2] here (Smith et al., 2024) and note¹²."
    default_out = pronunciations.apply_pronunciations(
        sample, entries={}, rules=pronunciations.DEFAULT_RULES
    )
    assert "[1, 2]" in default_out
    assert "(Smith et al., 2024)" in default_out
    assert "¹²" in default_out

    enabled_rules = {**pronunciations.DEFAULT_RULES, "citations": True}
    enabled_out = pronunciations.apply_pronunciations(
        sample, entries={}, rules=enabled_rules
    )
    assert "[1, 2]" not in enabled_out
    assert "(Smith et al., 2024)" not in enabled_out
    assert "¹²" not in enabled_out


def test_each_rule_can_be_disabled_independently(tmp_path):
    dict_file = tmp_path / "rules.yaml"
    dict_file.write_text(
        """\
rules:
  roman_headings: false
  references: false
  version_numbers: false
  units_and_ranges: false
  commit_hashes: false
  filenames: false
  code_identifiers: false
  citations: false
""",
        encoding="utf-8",
    )
    sample = "Chapter IV Fig. 3.2 v1.2.3 10–20ms 50MB a3f91c2e7b4d hello.txt ktlintFormat my_var [1, 2]"
    assert pronunciations.apply_pronunciations(sample, global_path=dict_file) == sample


# ---------- Story 04.03: server.py integration ----------


def test_server_clean_text_applies_and_reloads_dictionary(tmp_path, monkeypatch):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text("kubectl: cube c t l\n", encoding="utf-8")
    monkeypatch.setattr(pronunciations, "DEFAULT_DICT_PATH", dict_file)

    assert (
        server.clean_text("Run `kubectl` in **Chapter IV**")
        == "Run cube c t l in Chapter 4"
    )

    future = time.time() + 2
    dict_file.write_text(
        "kubectl:\n  say: kube control\n  enabled: true\n", encoding="utf-8"
    )
    os.utime(dict_file, (future, future))

    assert server.clean_text("Run `kubectl`") == "Run kube control"


# ---------- Story 04.04: CLI toggle & flags ----------


def test_set_word_enabled_preserves_comments_and_other_entries(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text(
        """\
# My dictionary header
kubectl:
  say: cube c t l
  enabled: true  # keep active

# Shorthand entry
nginx: engine x # web server

other:
  say: oh-ther
""",
        encoding="utf-8",
    )

    assert pronunciations.set_word_enabled(dict_file, "kubectl", False) is True
    assert pronunciations.set_word_enabled(dict_file, "nginx", False) is True
    assert pronunciations.set_word_enabled(dict_file, "other", False) is True
    assert pronunciations.set_word_enabled(dict_file, "missing", True) is False

    text = dict_file.read_text(encoding="utf-8")
    assert "# My dictionary header" in text
    assert "# keep active" in text
    assert "# Shorthand entry" in text
    assert "# web server" in text

    entries, _ = pronunciations.load_dictionary(global_path=dict_file)
    assert entries == {}

    assert pronunciations.set_word_enabled(dict_file, "kubectl", True) is True
    entries, _ = pronunciations.load_dictionary(global_path=dict_file)
    assert entries == {"kubectl": "cube c t l"}


def test_cli_parsers_accept_pronunciation_flags():
    for parser in (epub2audio.build_parser(), pdf2audio.build_parser()):
        args = parser.parse_args(["book.file", "--no-pronunciations"])
        assert args.no_pronunciations is True

        custom = Path("/tmp/custom.yaml")
        args2 = parser.parse_args(["book.file", "--pronunciations", str(custom)])
        assert args2.pronunciations == custom
        assert args2.no_pronunciations is False


# ---------- Settings window YAML CRUD helpers ----------


def test_list_entries_includes_disabled_and_effective_rules(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text(
        """\
kubectl: cube c t l
Kokoro:
  say: ko-ko-ro
  enabled: false
rules:
  citations: true
""",
        encoding="utf-8",
    )
    entries, rules = pronunciations.list_entries(dict_file)
    assert entries == [
        ("kubectl", "cube c t l", True),
        ("Kokoro", "ko-ko-ro", False),
    ]
    assert rules["citations"] is True
    assert rules["roman_headings"] is True


def test_set_rule_enabled_creates_file_and_preserves_comments(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    pronunciations.set_rule_enabled(dict_file, "citations", True)
    assert dict_file.is_file()
    _, rules = pronunciations.list_entries(dict_file)
    assert rules["citations"] is True

    # Add a comment and toggle another rule + existing rule
    text = "# keep me\n" + dict_file.read_text(encoding="utf-8")
    dict_file.write_text(text, encoding="utf-8")
    pronunciations.clear_cache()

    pronunciations.set_rule_enabled(dict_file, "roman_headings", False)
    pronunciations.set_rule_enabled(dict_file, "citations", False)
    updated = dict_file.read_text(encoding="utf-8")
    assert "# keep me" in updated
    _, rules = pronunciations.list_entries(dict_file)
    assert rules["citations"] is False
    assert rules["roman_headings"] is False


def test_upsert_and_remove_word_preserve_comments(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text("# header comment\nnginx: engine x\n", encoding="utf-8")

    pronunciations.upsert_word(dict_file, "kubectl", "cube c t l")
    entries, _ = pronunciations.list_entries(dict_file)
    assert ("nginx", "engine x", True) in entries
    assert ("kubectl", "cube c t l", True) in entries

    # Update existing shorthand entry
    pronunciations.upsert_word(dict_file, "nginx", "en-jin ex")
    entries, _ = pronunciations.list_entries(dict_file)
    assert ("nginx", "en-jin ex", True) in entries

    # Remove entry
    assert pronunciations.remove_word(dict_file, "kubectl") is True
    assert pronunciations.remove_word(dict_file, "missing") is False
    entries, _ = pronunciations.list_entries(dict_file)
    assert entries == [("nginx", "en-jin ex", True)]
    assert "# header comment" in dict_file.read_text(encoding="utf-8")


def test_upsert_word_rejects_blank_inputs(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    with pytest.raises(ValueError):
        pronunciations.upsert_word(dict_file, "   ", "say")
    with pytest.raises(ValueError):
        pronunciations.upsert_word(dict_file, "word", "")


def test_abbreviated_roman_headings_and_case_insensitive_entries(tmp_path):
    dict_file = tmp_path / "pronunciations.yaml"
    dict_file.write_text("kubectl: cube c t l\n", encoding="utf-8")

    assert (
        pronunciations.apply_pronunciations(
            "Ch. VII: KubeCtl installation guide.", global_path=dict_file
        )
        == "Chapter 7: cube c t l installation guide."
    )
    assert (
        pronunciations.apply_pronunciations(
            "See Sec. IV for details.", global_path=dict_file
        )
        == "See Section 4 for details."
    )
