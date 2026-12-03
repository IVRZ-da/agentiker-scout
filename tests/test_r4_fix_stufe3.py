"""Runde-4-Fix Stufe 3: ERE-Muster duerfen nicht per Python-re zugeordnet werden.

R4-18: `grep -E` und Python-`re` lesen `[[:space:]]`, `\\d` oder `\\<` anders.
Der gemeinsame Chunk-Lauf filtert jede Zeile zusaetzlich per `re` — dabei
entstanden Falschtreffer (`\\d` gegen "3") und stille Verluste
(`[[:space:]]`). Solche Muster laufen jetzt einzeln, ohne Nachfilter.

R5-09/R5-46 (Runde 5): Die Markerliste ist gegen GNU grep 3.11 einzeln
nachgemessen. `\\s`/`\\S` stimmen zeilenweise mit `re` ueberein und gehoeren
NICHT hinein (sonst liefen 27 von 67 Patterns einzeln mit eigenem Timeout);
`\\A`/`\\Z` sind in grep Literale, in `re` Anker und fehlten — der Nachfilter
erfand dort Treffer.
"""
from __future__ import annotations

import pytest

from scout.shared.grep_batch import _ere_only, grep_batch


@pytest.mark.parametrize("query", [
    "a[[:space:]]b",
    "[[:alpha:]]+",
    r"\d{3}",
    r"\D+",
    r"foo\<bar",
    r"bar\>",
    r"\p{L}",
    r"\P{L}",
    r"foo\z",
    r"\Afoo",
    r"foo\Z",
])
def test_ere_only_recognises_foreign_syntax(query):
    assert _ere_only(query) is True


@pytest.mark.parametrize("query", [
    r"def \w+\(",
    r"assert\b",
    r"(foo|bar)",
    "console\\.log\\(",
])
def test_plain_patterns_stay_in_the_chunk(query):
    assert _ere_only(query) is False


@pytest.mark.parametrize("query", [
    r"a\sb",
    r"a\Sb",
    r"^\s+$",
])
def test_whitespace_escapes_are_ere_only(query):
    r"""R7-30 (korrigiert R5-09): ``\s``/``\S`` laufen einzeln.

    ``re.\s`` kennt Unicode-Leerraum (NBSP U+00A0), GNU grep nicht. Im
    gemeinsamen Chunk ordnete der Python-Nachfilter deshalb Treffer zu, die
    grep nie findet. Im Einzellauf entscheidet grep allein.
    """
    assert _ere_only(query) is True


def test_posix_class_finds_the_line(tmp_path):
    """grep -E findet die Zeile, `re` liest `[[:space:]]` als Literale."""
    (tmp_path / "a.py").write_text("a b\n", encoding="utf-8")
    status: dict[str, str] = {}
    result = grep_batch([{"pattern_id": "P", "scan_query": "a[[:space:]]b"}],
                        str(tmp_path), status=status)
    assert len(result["P"]) == 1
    assert result["P"][0]["line"] == 1


def test_backslash_d_does_not_invent_a_hit(tmp_path):
    """`\\d` ist in ERE ein literales d, in `re` eine Ziffer — kein Falschtreffer."""
    (tmp_path / "n.py").write_text("total = 3\n", encoding="utf-8")
    result = grep_batch([{"pattern_id": "X_digit", "scan_query": r"\d"},
                         {"pattern_id": "Y_eq", "scan_query": "="}], str(tmp_path))
    assert result["X_digit"] == []
    assert len(result["Y_eq"]) == 1


def test_gnu_word_boundary_finds_the_line(tmp_path):
    (tmp_path / "w.py").write_text("foo bar\nxbar\n", encoding="utf-8")
    result = grep_batch([{"pattern_id": "W", "scan_query": r"\<bar"}], str(tmp_path))
    assert [hit["line"] for hit in result["W"]] == [1]


def test_batch_anchors_do_not_invent_hits(tmp_path):
    """R5-46: `\\A`/`\\Z` sind in grep Literale ("Afoo"/"barZ"), in `re` Anker.

    Der Nachfilter des Chunk-Laufs haette die von einem Nachbar-Pattern
    gelieferten Zeilen als Treffer von ``\\Afoo``/``bar\\Z`` gemeldet, obwohl
    grep diese Muster dort nie findet.
    """
    (tmp_path / "a.py").write_text("foo = 1\nbar = 2\n", encoding="utf-8")
    result = grep_batch([
        {"pattern_id": "START", "scan_query": r"\Afoo"},
        {"pattern_id": "END", "scan_query": r"bar\Z"},
        {"pattern_id": "FOO", "scan_query": "foo"},
        {"pattern_id": "BAR", "scan_query": "bar"},
    ], str(tmp_path))
    assert len(result["FOO"]) == 1
    assert len(result["BAR"]) == 1
    assert result["START"] == [], "re-Anker erfand einen Treffer, den grep nicht hat"
    assert result["END"] == [], "re-Anker erfand einen Treffer, den grep nicht hat"


def test_glob_still_applies_to_single_runs(tmp_path):
    """Der Einzellauf darf den Dateifilter nicht umgehen."""
    (tmp_path / "a.py").write_text("x y\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("x y\n", encoding="utf-8")
    result = grep_batch([{"pattern_id": "P", "scan_query": "x[[:space:]]y",
                          "scan_file_glob": "*.py"}], str(tmp_path))
    assert [hit["file"].rsplit("/", 1)[-1] for hit in result["P"]] == ["a.py"]
