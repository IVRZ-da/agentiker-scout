"""Sammel-grep: viele Patterns, wenige Subprozesse.

Der Kern der Aenderung ist nicht nur Geschwindigkeit, sondern Korrektheit:
Patterns sind BRE, ein einziges ungueltiges ERE-Pattern darf den Batch nicht
kippen und kein Pattern darf stillschweigend verschwinden.
"""
from __future__ import annotations

import subprocess

import pytest

from scout.shared.grep_batch import build_include_flags, grep_batch


def test_build_include_flags_single():
    assert build_include_flags("*.ts") == ("--include", "*.ts")


def test_build_include_flags_multiple():
    assert build_include_flags("**/*.{ts,tsx}") == (
        "--include", "*.ts", "--include", "*.tsx",
    )


def test_build_include_flags_empty():
    assert build_include_flags("") == ()


def test_grep_batch_finds_each_pattern(tmp_path):
    (tmp_path / "a.py").write_text("api_key = 'x'\neval('1')\npass\n")
    (tmp_path / "b.ts").write_text("const secret = 'y';\n")

    patterns = [
        {"pattern_id": "S1", "scan_query": "api_key", "scan_file_glob": "*.py"},
        {"pattern_id": "S2", "scan_query": "eval(", "scan_file_glob": "*.py"},
        {"pattern_id": "S3", "scan_query": "secret", "scan_file_glob": "*.ts"},
    ]
    result = grep_batch(patterns, str(tmp_path))

    assert result["S1"][0]["file"].endswith("a.py")
    assert result["S1"][0]["line"] == 1
    # "eval(" ist BRE-gueltig, aber kein Python-Regex -> Literal-Fallback
    assert result["S2"][0]["line"] == 2
    assert result["S3"][0]["file"].endswith("b.ts")


def test_grep_batch_groups_by_include(tmp_path, monkeypatch):
    """Gleiche Globs teilen sich einen Prozess, verschiedene bekommen eigene."""
    (tmp_path / "a.py").write_text("alpha\n")
    (tmp_path / "b.ts").write_text("beta\n")

    calls: list[list[str]] = []
    real_run = subprocess.run

    def counting_run(cmd, *args, **kwargs):
        calls.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr("scout.shared.grep_batch.subprocess.run", counting_run)

    patterns = [
        {"pattern_id": f"P{i}", "scan_query": "alpha", "scan_file_glob": "*.py"}
        for i in range(5)
    ] + [
        {"pattern_id": f"Q{i}", "scan_query": "beta", "scan_file_glob": "*.ts"}
        for i in range(5)
    ]
    grep_batch(patterns, str(tmp_path))

    # 10 Patterns, 2 Glob-Gruppen -> 2 Prozesse statt 10
    assert len(calls) == 2, calls


def test_grep_batch_empty_patterns_makes_no_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "scout.shared.grep_batch.subprocess.run",
        lambda *a, **k: calls.append(a) or pytest.fail("kein Aufruf erwartet"),
    )
    assert grep_batch([], "/tmp") == {}
    assert calls == []


def test_grep_batch_skips_pattern_without_query(tmp_path):
    result = grep_batch([{"pattern_id": "X"}], str(tmp_path))
    assert "X" not in result


def test_grep_batch_survives_missing_binary(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise FileNotFoundError("grep weg")

    monkeypatch.setattr("scout.shared.grep_batch.subprocess.run", boom)
    result = grep_batch([{"pattern_id": "S1", "scan_query": "x"}], str(tmp_path))
    assert result == {"S1": []}


def test_grep_batch_survives_timeout(tmp_path, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="grep", timeout=1)

    monkeypatch.setattr("scout.shared.grep_batch.subprocess.run", timeout)
    result = grep_batch([{"pattern_id": "S1", "scan_query": "x"}], str(tmp_path))
    assert result == {"S1": []}


def test_grep_batch_handles_colons_in_path(tmp_path):
    sub = tmp_path / "weird:name"
    sub.mkdir()
    (sub / "f.py").write_text("needle\n")

    result = grep_batch([{"pattern_id": "S1", "scan_query": "needle"}], str(tmp_path))
    assert result["S1"], "Treffer mit Doppelpunkt im Pfad ging verloren"
    assert result["S1"][0]["line"] == 1


def test_grep_batch_returns_empty_list_for_no_match(tmp_path):
    (tmp_path / "a.py").write_text("nichts\n")
    result = grep_batch([{"pattern_id": "S1", "scan_query": "zzz"}], str(tmp_path))
    assert result["S1"] == []


def test_invalid_ere_pattern_does_not_kill_the_chunk(tmp_path, monkeypatch):
    """Ein kaputtes ERE-Pattern (unbalancierte Klammer) darf die Nachbarn nicht verschlucken."""
    (tmp_path / "a.py").write_text("needle_one\nneedle_two\n")

    patterns = [
        {"pattern_id": "GUT1", "scan_query": "needle_one"},
        {"pattern_id": "KAPUTT", "scan_query": "a(b"},   # ungueltig fuer grep -E
        {"pattern_id": "GUT2", "scan_query": "needle_two"},
    ]
    result = grep_batch(patterns, str(tmp_path))

    assert result["GUT1"], "guter Nachbar verlor seine Treffer"
    assert result["GUT2"], "guter Nachbar verlor seine Treffer"
    assert result["KAPUTT"] == []


def test_hit_behind_column_300_is_found(tmp_path):
    """Gematcht wird gegen den vollen Zeileninhalt, nicht die 300-Zeichen-Kopie."""
    padding = "x" * 400
    (tmp_path / "long.py").write_text(
        f"{padding} api_key = 'abcdefghijklmnop1234'\n", encoding="utf-8")
    result = grep_batch([{"pattern_id": "S",
                          "scan_query": r"api_key\s*=\s*'[A-Za-z0-9_]{16,}'"}], str(tmp_path))
    assert result["S"], "Treffer hinter Spalte 300 ging verloren"


def test_leading_whitespace_anchor_is_found(tmp_path):
    """Ein Pattern mit fuehrendem Whitespace-Anker darf nicht am strip() scheitern."""
    (tmp_path / "anch.py").write_text("    assert x == 1\n", encoding="utf-8")
    result = grep_batch([{"pattern_id": "A", "scan_query": r"^    assert "}], str(tmp_path))
    assert result["A"], "Whitespace-Anker traf nicht"


def test_literal_paren_falls_back_to_fixed_string(tmp_path, monkeypatch):
    """ERE kennt "eval(" nicht (unbalancierte Klammer) — der Fixed-Fallback muss greifen."""
    calls: list[list[str]] = []
    real_run = subprocess.run

    def counting(cmd, *args, **kwargs):
        calls.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr("scout.shared.grep_batch.subprocess.run", counting)
    (tmp_path / "f.py").write_text("eval('1')\nneedle\n", encoding="utf-8")

    result = grep_batch([
        {"pattern_id": "A", "scan_query": "eval("},
        {"pattern_id": "B", "scan_query": "needle"},
    ], str(tmp_path))

    assert result["A"], "Literal-Fallback verlor den eval(-Treffer"
    assert result["B"], "guter Nachbar verlor seine Treffer"
    assert len(calls) > 1, f"keine Eskalation nach rc=2: {calls}"

def test_unreadable_file_does_not_drop_hits(tmp_path):
    """C1: grep rc=2 bei Datei-Fehlern darf die Treffer der anderen nicht wegwerfen.

    Vorher gab _run_grep None zurueck, der -F-Fallback fand das Regex-Literal
    nie — ein unlesbares File loeschte den ganzen Lauf.
    """
    import os

    if os.geteuid() == 0:
        pytest.skip("root ignoriert Dateirechte — Fall nicht reproduzierbar")

    (tmp_path / "good.py").write_text("eval(user_input)\n", encoding="utf-8")
    locked = tmp_path / "locked.py"
    locked.write_text("x = 1\n", encoding="utf-8")
    locked.chmod(0o000)
    try:
        result = grep_batch(
            [{"pattern_id": "X1", "scan_query": "eval\\("}], str(tmp_path))
    finally:
        locked.chmod(0o644)

    assert len(result["X1"]) == 1, result
    assert result["X1"][0]["file"].endswith("good.py")


def test_invalid_pattern_still_falls_back(tmp_path):
    """C1: ein echter Pattern-Fehler bleibt ein Fallback-Fall (rc=2, kein Treffer)."""
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    result = grep_batch(
        [{"pattern_id": "X2", "scan_query": "eval("}], str(tmp_path))
    # Kein Absturz; das Pattern wird als Fixed-String nachgefasst.
    assert "X2" in result

def test_unreadable_file_named_invalid_keeps_hits(tmp_path):
    """Ein Dateiname mit 'invalid' darf die Treffer nicht wegwerfen.

    Die erste C1-Fassung pruefte stderr auf Schluesselwoerter — hiess die
    unlesbare Datei 'invalid_creds.py', wurde stdout verworfen und der Effekt
    kehrte zurueck. Jetzt entscheidet allein: nicht-leeres stdout = Datei-Fehler.
    """
    import os

    if os.geteuid() == 0:
        pytest.skip("root ignoriert Dateirechte — Fall nicht reproduzierbar")

    (tmp_path / "good.py").write_text("eval(user_input)\n", encoding="utf-8")
    locked = tmp_path / "invalid_creds.py"
    locked.write_text("x = 1\n", encoding="utf-8")
    locked.chmod(0o000)
    try:
        result = grep_batch(
            [{"pattern_id": "X3", "scan_query": "eval\\("}], str(tmp_path))
    finally:
        locked.chmod(0o644)

    assert len(result["X3"]) == 1, result

def test_timeout_is_reported_not_swallowed(tmp_path):
    """C4: ein Timeout darf nicht als 'keine Treffer' zurueckkommen."""
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    status: dict[str, str] = {}
    result = grep_batch(
        [{"pattern_id": "T1", "scan_query": "x = 1"}], str(tmp_path),
        timeout=0.0001, status=status)
    assert result["T1"] == []
    assert status.get("T1") == "timeout"


def test_missing_project_path_is_reported(tmp_path):
    """C5: ein nicht existierender Pfad ist ein Fehler, nicht 'sauber'."""
    status: dict[str, str] = {}
    result = grep_batch(
        [{"pattern_id": "M1", "scan_query": "import"}],
        str(tmp_path / "gibt-es-nicht"), status=status)
    assert result["M1"] == []
    assert status.get("M1") == "missing_path"


def test_status_stays_empty_on_a_normal_run(tmp_path):
    (tmp_path / "a.py").write_text("import os\n", encoding="utf-8")
    status: dict[str, str] = {}
    result = grep_batch(
        [{"pattern_id": "N1", "scan_query": "import"}], str(tmp_path), status=status)
    assert len(result["N1"]) == 1
    assert status == {}

def test_unreadable_directory_is_reported(tmp_path):
    """C5: chmod 000 auf der Wurzel ist ein Fehler, nicht 'keine Treffer'."""
    import os

    if os.geteuid() == 0:
        pytest.skip("root ignoriert Dateirechte — Fall nicht reproduzierbar")

    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.py").write_text("import os\n", encoding="utf-8")
    root.chmod(0o000)
    status: dict[str, str] = {}
    try:
        result = grep_batch(
            [{"pattern_id": "R1", "scan_query": "import"}], str(root), status=status)
    finally:
        root.chmod(0o755)

    assert result["R1"] == []
    assert status.get("R1") == "unreadable"
