"""R11-Regressionen: Scan-Wahrheit & Engine (Fixwelle 2, 0.6.38).

* R11-13 ein nicht existierender Scan-Pfad endete als "status: ok, keine
  Treffer" — ein Ausfall sah wie ein sauberes Ergebnis aus.
* R11-14 ``start`` prueft mit ``expanduser``, speicherte aber das Rohargument;
  ``~`` lief anschliessend in ``missing_path``.
* S2-03 ``patterns="security"`` (Skalar) wurde zeichenweise zerlegt.
* S2-04 die Antwort kappte ``auto_findings`` auf 20, ohne die Differenz zu
  nennen.
* R11-11 Fixture-Treffer erben die Pattern-Severity (S023 = P0).
* S2-01 ein Dateiname mit ``\\n`` zerlegte die grep-Ausgabe.
* S3-02 vier haengende Calls legten jeden Folge-Dispatch lahm.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
if str(PLUGIN_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT.parent))

from scout.analysis.tools import base as analysis_base  # noqa: E402
from scout.bughunt.core import persistence  # noqa: E402
from scout.bughunt.tools import scan as scan_tools  # noqa: E402
from scout.bughunt.tools import session as session_tools  # noqa: E402
from scout.shared.grep_batch import _parse_grep_line, _split_grep_records  # noqa: E402


@pytest.fixture
def sessions_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(persistence, "SESSIONS_DIR", tmp_path)
    return tmp_path


def _start(sessions_dir, project=None):
    out = json.loads(session_tools.bug_hunt_start(
        {"project": str(project or sessions_dir)}))
    assert out.get("session_id"), out
    return out["session_id"]


# ---------------------------------------------------------------------------
# R11-13 / R11-14: Pfad-Wahrheit
# ---------------------------------------------------------------------------


def test_scan_rejects_missing_path(sessions_dir):
    sid = _start(sessions_dir)
    out = json.loads(scan_tools.bug_hunt_scan(
        {"session_id": sid, "patterns": ["security"], "path": "/tmp/gibt-es-nicht-r11"}))

    assert out["status"] == "error"
    assert "existiert nicht" in out["message"]

def test_start_expands_tilde(sessions_dir, monkeypatch):
    monkeypatch.setenv("HOME", str(sessions_dir))
    out = json.loads(session_tools.bug_hunt_start({"project": "~"}))

    assert out["project"] == str(sessions_dir), out["project"]


def test_start_stores_expanded_path_that_scan_accepts(sessions_dir, monkeypatch):
    """Was ``start`` speichert, muss ``scan`` wiederfinden (R11-14)."""
    monkeypatch.setenv("HOME", str(sessions_dir))
    sid = json.loads(session_tools.bug_hunt_start({"project": "~"}))["session_id"]

    out = json.loads(scan_tools.bug_hunt_scan(
        {"session_id": sid, "patterns": ["security"], "auto_add_findings": False}))

    assert out["status"] == "ok", out


# ---------------------------------------------------------------------------
# S2-03: patterns-Typ
# ---------------------------------------------------------------------------


def test_patterns_as_string_is_one_category(sessions_dir, monkeypatch):
    sid = _start(sessions_dir)
    seen: dict = {}

    def fake_batch(pattern_dicts, path, **kwargs):
        seen["count"] = len(pattern_dicts)
        return {"auto_findings": [], "auto_count": 0,
                "manual_instructions": [], "scan_notes": []}

    monkeypatch.setattr("scout.bughunt.bughunt_scanrunner.batch_grep_scans", fake_batch)

    out = json.loads(scan_tools.bug_hunt_scan(
        {"session_id": sid, "patterns": "security", "auto_add_findings": False}))

    assert out["status"] == "ok", out
    assert seen["count"] > 1, "String wurde zeichenweise zerlegt"
    assert out["patterns_requested"] == ["security"]


def test_patterns_none_is_rejected_like_empty(sessions_dir):
    sid = _start(sessions_dir)
    out = json.loads(scan_tools.bug_hunt_scan({"session_id": sid, "patterns": None}))
    assert out["status"] == "error"
    assert "erforderlich" in out["message"]


# ---------------------------------------------------------------------------
# S2-04: auto_findings-Cap sichtbar
# ---------------------------------------------------------------------------


def test_auto_findings_omitted_is_reported(sessions_dir, monkeypatch):
    sid = _start(sessions_dir)
    candidates = [
        {"title": f"Treffer {i}", "severity": "P3", "file": f"/src/f{i}.py",
         "line": i + 1, "evidence": "x", "pattern_id": "S002"}
        for i in range(25)
    ]

    def fake_batch(pattern_dicts, path, **kwargs):
        return {"auto_findings": candidates, "auto_count": len(candidates),
                "manual_instructions": [], "scan_notes": []}

    monkeypatch.setattr("scout.bughunt.bughunt_scanrunner.batch_grep_scans", fake_batch)

    out = json.loads(scan_tools.bug_hunt_scan(
        {"session_id": sid, "patterns": ["security"]}))

    assert len(out["auto_findings"]) == 20
    assert out["auto_findings_omitted"] == 5


# ---------------------------------------------------------------------------
# R11-11: Fixture-Severity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("severity,path,expected", [
    ("P0", "/repo/tests/test_scan.py", "P3"),
    ("P0", "/repo/src/main.py", "P0"),
    ("P1", "/repo/conftest.py", "P3"),
    ("P1", "/repo/e2e/login.spec.ts", "P3"),
    # R14-12: auch P2 wird gedeckelt (C011 aus tests/ bestimmte die Bilanz).
    ("P2", "/repo/tests/test_scan.py", "P3"),
    ("P0", "", "P0"),
])
def test_fixture_hits_are_capped(severity, path, expected):
    assert scan_tools._capped_severity(severity, path) == expected


def test_auto_finding_in_tests_is_not_p0(sessions_dir, monkeypatch):
    sid = _start(sessions_dir)

    def fake_batch(pattern_dicts, path, **kwargs):
        return {"auto_findings": [{
            "title": "Command Injection", "severity": "P0",
            "file": "/repo/tests/test_x.py", "line": 3,
            "pattern_id": "S023", "description": "shell=True in Fixture",
        }], "auto_count": 1, "manual_instructions": [], "scan_notes": []}

    monkeypatch.setattr("scout.bughunt.bughunt_scanrunner.batch_grep_scans", fake_batch)

    out = json.loads(scan_tools.bug_hunt_scan(
        {"session_id": sid, "patterns": ["security"],
         # T3: Fixture-Pfade sind per Default uebersprungen; der Deckel-Test
         # braucht sie ausdruecklich.
         "filter": {"include_tests": True}}))
    finding = persistence.load_session(sid).findings[0]

    assert finding["severity"] == "P3", out
    assert "Fixture-Pfad" in finding["description"]


# ---------------------------------------------------------------------------
# S2-01: NUL-Records
# ---------------------------------------------------------------------------


def test_split_grep_records_keeps_newline_in_filename():
    raw = "a\nb.py\0" + "7:SECRET_TOKEN\n" + "ok.py\0" + "3:plain\n"
    records = _split_grep_records(raw)

    assert len(records) == 2, records
    first = _parse_grep_line(records[0])
    assert first is not None
    assert first["file"] == "a\nb.py"
    assert first["line"] == 7
    assert _parse_grep_line(records[1])["file"] == "ok.py"


def test_split_grep_records_without_nul_uses_lines():
    assert _split_grep_records("a.py:1:x\nb.py:2:y\n") == ["a.py:1:x", "b.py:2:y"]
    assert _split_grep_records("") == []


# ---------------------------------------------------------------------------
# S3-02: Dispatch-Isolation
# ---------------------------------------------------------------------------


def test_hanging_calls_do_not_starve_following_dispatch(monkeypatch):
    """Vier Haenger in Lauf 1 duerfen Lauf 2 nicht in den Timeout ziehen."""
    hangers = [{"key": f"k{i}", "name": "slow", "kwargs": {}} for i in range(4)]

    monkeypatch.setattr(
        analysis_base, "_run_tool",
        lambda name, **kw: time.sleep(0.4) or {"slow": True},
    )
    first = analysis_base._parallel_dispatch(hangers, timeout=0.05)
    assert sum(1 for k in first if k.startswith("k")) == 4

    monkeypatch.setattr(analysis_base, "_run_tool", lambda name, **kw: {"fast": True})
    second = analysis_base._parallel_dispatch(
        [{"key": "fast", "name": "fast", "kwargs": {}}], timeout=1)

    assert second.get("fast") == {"fast": True}
    assert "fast_error" not in second
