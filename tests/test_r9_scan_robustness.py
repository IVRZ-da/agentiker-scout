"""Runde 9, Welle 1 — Scan-Robustheit (R9-01, R9-19, R9-20, R9-21).

* R9-01 — ``_glob_regex`` wirft bei ``[]``/``[z-a]`` ein ``re.PatternError``.
  ``_glob_is_valid`` zaehlte nur Klammern und hielt beide fuer gueltig; der
  Fehler lief aus ``regex_batch``, ``grep_batch`` und ``batch_grep_scans``
  heraus und riss den ganzen Lauf ab.
* R9-19 — ``invalid_glob`` wurde von ``partial`` ueberschrieben (Vertrag
  R5-10), und ``regex_batch`` kannte den Status gar nicht.
* R9-20 — die Vorab-Pruefung lief ueber den ganzen Baum inklusive
  ``node_modules`` und ``--exclude``-Dateien; eine dort gesperrte Datei
  erzeugte dauerhaft ``partial``, obwohl grep sie nie oeffnet.
* R9-21 — ``regex_batch`` las Symlink-Ziele ausserhalb der Projektwurzel und
  meldete sie als Projektfund; ``grep_batch`` verwirft sie seit R7-05.

Die Tests fahren den echten ``grep`` und die echte Python-Engine — die
Divergenz zwischen Glob-Parser und ``re`` ist genau der Gegenstand.
"""
from __future__ import annotations

import os
import stat
import sys

import pytest

from scout.bughunt.bughunt_scanrunner import batch_grep_scans
from scout.shared.grep_batch import _glob_is_valid, clear_scan_cache, grep_batch
from scout.shared.regex_scan import regex_batch

pytestmark = pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="chmod-basierte Lesefehler greifen als root nicht",
)


def _pattern(glob: str, query: str = "secret", pid: str = "P") -> dict:
    return {"pattern_id": pid, "scan_query": query, "scan_file_glob": glob}


def _locked(path) -> None:
    """Datei anlegen und fuer alle unlesbar machen."""
    path.write_text("secret = 1\n", encoding="utf-8")
    path.chmod(0)


def _unlock(path) -> None:
    try:
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


@pytest.fixture(autouse=True)
def _cache_reset():
    clear_scan_cache()
    yield
    clear_scan_cache()


# ---------------------------------------------------------------------------
# R9-01 — kaputter Glob darf nicht werfen
# ---------------------------------------------------------------------------

class TestGlobValidation:
    def test_unbalanced_class_is_invalid(self):
        assert _glob_is_valid("[a-") is False

    def test_empty_class_is_invalid(self):
        # vorher True: die Klammer-Bilanz stimmt, erst `re` scheitert
        assert _glob_is_valid("[]") is False

    def test_reversed_range_is_invalid(self):
        assert _glob_is_valid("[z-a]/*.py") is False

    def test_regular_globs_stay_valid(self):
        for glob in ("*.py", "**/*.py", "src/*.{ts,tsx}", "[abc]/*.py", "**/*"):
            assert _glob_is_valid(glob) is True, glob

    def test_regex_batch_returns_hits_instead_of_raising(self, tmp_path):
        (tmp_path / "a.py").write_text("secret = 1\n", encoding="utf-8")
        status: dict[str, str] = {}
        hits = regex_batch([_pattern("[]")], str(tmp_path), status=status)
        assert len(hits["P"]) == 1
        assert status["P"] == "invalid_glob"

    def test_grep_batch_returns_hits_instead_of_raising(self, tmp_path):
        (tmp_path / "a.py").write_text("secret = 1\n", encoding="utf-8")
        status: dict[str, str] = {}
        hits = grep_batch([_pattern("[z-a]/*.py")], str(tmp_path), status=status)
        assert len(hits["P"]) == 1
        assert status["P"] == "invalid_glob"

    def test_scanrunner_does_not_propagate_the_error(self, tmp_path):
        (tmp_path / "app.py").write_text("secret = 1\n", encoding="utf-8")
        pats = [{"pattern_id": "C1", "name": "c", "severity": "P2",
                 "scan_type": "regex", "scan_query": "secret",
                 "scan_file_glob": "[]"}]
        result = batch_grep_scans(pats, str(tmp_path))
        assert result["auto_count"] == 1


# ---------------------------------------------------------------------------
# R9-19 — invalid_glob bleibt invalid_glob
# ---------------------------------------------------------------------------

class TestInvalidGlobPrecedence:
    def test_regex_batch_reports_unclosed_class(self, tmp_path):
        (tmp_path / "a.py").write_text("secret = 1\n", encoding="utf-8")
        status: dict[str, str] = {}
        regex_batch([_pattern("[a-")], str(tmp_path), status=status)
        assert status["P"] == "invalid_glob"

    def test_partial_does_not_overwrite_invalid_glob(self, tmp_path):
        """R5-10: der Glob galt fuer den ganzen Lauf — die Luecke ist die
        schwaechere Aussage."""
        (tmp_path / "a.py").write_text("secret = 1\n", encoding="utf-8")
        locked = tmp_path / "locked"
        locked.mkdir()
        _locked(locked / "x.py")
        try:
            status: dict[str, str] = {}
            grep_batch([_pattern("[a-")], str(tmp_path), status=status)
            assert status["P"] == "invalid_glob"
        finally:
            _unlock(locked / "x.py")


# ---------------------------------------------------------------------------
# R9-20 — die Vorab-Pruefung respektiert die Ausschluesse
# ---------------------------------------------------------------------------

class TestExcludedPathsAreNotGaps:
    def test_unreadable_file_in_node_modules_is_no_gap(self, tmp_path):
        (tmp_path / "a.py").write_text("secret = 1\n", encoding="utf-8")
        pkg = tmp_path / "node_modules" / "pkg"
        pkg.mkdir(parents=True)
        _locked(pkg / "x.py")
        try:
            status: dict[str, str] = {}
            grep_batch([_pattern("*.py")], str(tmp_path), status=status)
            assert status == {}
        finally:
            _unlock(pkg / "x.py")

    def test_unreadable_excluded_file_is_no_gap(self, tmp_path):
        (tmp_path / "a.py").write_text("secret = 1\n", encoding="utf-8")
        _locked(tmp_path / "bundle.min.js")
        try:
            status: dict[str, str] = {}
            grep_batch([_pattern("*.{py,js}")], str(tmp_path), status=status)
            assert status == {}
        finally:
            _unlock(tmp_path / "bundle.min.js")

    def test_matching_unreadable_file_stays_a_gap(self, tmp_path):
        """Gegenprobe: ohne die Ausschluesse muss die Luecke sichtbar bleiben."""
        (tmp_path / "a.py").write_text("secret = 1\n", encoding="utf-8")
        _locked(tmp_path / "b.py")
        try:
            status: dict[str, str] = {}
            grep_batch([_pattern("*.py")], str(tmp_path), status=status)
            assert status.get("P") == "partial"
        finally:
            _unlock(tmp_path / "b.py")


# ---------------------------------------------------------------------------
# R9-21 — kein Fund hinter einem Symlink nach draussen
# ---------------------------------------------------------------------------

class TestSymlinkEscape:
    def test_regex_batch_ignores_target_outside_root(self, tmp_path):
        root = tmp_path / "proj"
        root.mkdir()
        (root / "a.py").write_text("secret = 1\n", encoding="utf-8")
        outside = tmp_path / "aussen.py"
        outside.write_text("secret = 999\n", encoding="utf-8")
        (root / "link.py").symlink_to(outside)

        status: dict[str, str] = {}
        hits = regex_batch([_pattern("**/*.py")], str(root), status=status)
        files = {os.path.basename(hit["file"]) for hit in hits["P"]}
        assert files == {"a.py"}
        assert status == {}

    def test_regex_batch_keeps_internal_symlink(self, tmp_path):
        root = tmp_path / "proj"
        root.mkdir()
        (root / "a.py").write_text("secret = 1\n", encoding="utf-8")
        (root / "link.py").symlink_to(root / "a.py")
        hits = regex_batch([_pattern("**/*.py")], str(root))
        files = {os.path.basename(hit["file"]) for hit in hits["P"]}
        assert files == {"a.py", "link.py"}

    def test_grep_batch_has_the_same_border(self, tmp_path):
        root = tmp_path / "proj"
        root.mkdir()
        (root / "a.py").write_text("secret = 1\n", encoding="utf-8")
        outside = tmp_path / "aussen.py"
        outside.write_text("secret = 999\n", encoding="utf-8")
        (root / "link.py").symlink_to(outside)
        hits = grep_batch([_pattern("**/*.py")], str(root))
        files = {os.path.basename(hit["file"]) for hit in hits["P"]}
        assert files == {"a.py"}


@pytest.mark.skipif(sys.version_info < (3, 8), reason="nur zur Sicherheit")
def test_module_imports_are_wired():
    """Die neuen Helfer sind erreichbar (kein toter Import)."""
    from scout.shared import grep_batch as gb

    assert callable(gb._set_status)
    assert gb._STATUS_PRECEDENCE["invalid_glob"] > gb._STATUS_PRECEDENCE["partial"]
