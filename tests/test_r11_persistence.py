"""R11-Regressionen: Persistenz (Fixwelle 3, 0.6.39).

* S1-02 eine nicht hashbare Finding-``id`` liess ``save_session`` mit
  ``TypeError`` sterben — ohne Store-Defekt-Meldung.
* S1-03 ``_apply_payload`` setzte jedes Top-Level-Feld per ``setattr`` und
  verdeckte damit Methoden.
* S1-01 der id-Merge zog nur Textfelder nach; ``line``/``file`` gingen verloren.
* S1-04 Cleanup raeumte nur ``*.json`` — ``.lock`` und Crash-``.tmp`` blieben.
* S1-05 Pattern-Update ueberschrieb Metadaten mit Tool-Defaults, Nicht-String-
  Felder starben mit ``AttributeError`` statt ``ValueError``.
* S1-06 int-ids aus Altbestand waren ueber ``triage`` unerreichbar.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
if str(PLUGIN_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT.parent))

from scout.bughunt.core import patterns as patterns_mod  # noqa: E402
from scout.bughunt.core import persistence  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Session-Store in tmp_path."""
    monkeypatch.setattr(persistence, "SESSIONS_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def pattern_store(tmp_path, monkeypatch):
    monkeypatch.setattr(patterns_mod, "PATTERNS_DIR", tmp_path)
    monkeypatch.setattr(patterns_mod, "CUSTOM_PATTERNS_FILE", tmp_path / "custom_patterns.json")
    return tmp_path


def _write(path: Path, data) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


# ---------------------------------------------------------------------------
# S1-02 / S1-06: ids
# ---------------------------------------------------------------------------


def test_unhashable_id_is_reported_as_store_defect(store):
    _write(store / "kaputt00001.json", {
        "session_id": "kaputt00001", "project": "/test", "status": "open",
        "findings": [{"id": ["nicht", "hashbar"], "title": "X", "severity": "P2"}],
    })

    reason = persistence.session_load_error("kaputt00001")
    assert reason and "nicht hashbar" in reason

    session = persistence.BugHuntSession(project="/test")
    session.session_id = "kaputt00001"
    with pytest.raises(persistence.SessionUnreadableError):
        persistence.save_session(session)


def test_int_id_is_normalized_on_load(store):
    _write(store / "altbestand01.json", {
        "session_id": "altbestand01", "project": "/test", "status": "open",
        "findings": [{"id": 123, "title": "X", "severity": "P2", "file": "a.py", "line": 1}],
    })

    session = persistence.load_session("altbestand01")
    assert session is not None
    assert session.findings[0]["id"] == "123"


# ---------------------------------------------------------------------------
# S1-01: Merge zieht die Fundstelle nach
# ---------------------------------------------------------------------------


def test_merge_lifts_line_and_file():
    winner = {"id": "a", "line": 0, "column": 0, "file": "", "evidence": ""}
    loser = {"id": "b", "line": 42, "column": 7, "file": "src/x.py", "evidence": "beweis"}

    merged = persistence._merge_finding_fields(winner, loser, lift_severity=False)

    assert merged["line"] == 42
    assert merged["column"] == 7
    assert merged["file"] == "src/x.py"
    assert merged["evidence"] == "beweis"
    assert merged["id"] == "a"


def test_merge_keeps_existing_line():
    winner = {"id": "a", "line": 9, "file": "w.py"}
    loser = {"id": "b", "line": 42, "file": "l.py"}

    merged = persistence._merge_finding_fields(winner, loser, lift_severity=False)
    assert merged["line"] == 9
    assert merged["file"] == "w.py"


# ---------------------------------------------------------------------------
# S1-03: _apply_payload verdeckt keine Methoden
# ---------------------------------------------------------------------------


def test_apply_payload_does_not_shadow_methods():
    session = persistence.BugHuntSession(project="/alt")

    persistence._apply_payload(session, {
        "project": "/neu",
        "close": "boese",
        "to_dict": "auch-boese",
    })

    assert session.project == "/neu"
    assert callable(session.to_dict)
    assert isinstance(session.to_dict(), dict)
    assert session.extra.get("close") == "boese"


# ---------------------------------------------------------------------------
# S1-04: Cleanup raeumt Lock und Crash-Reste
# ---------------------------------------------------------------------------


def test_cleanup_removes_lock_of_deleted_session(store):
    old = store / "alt00000001.json"
    _write(old, {"session_id": "alt00000001", "project": "/test", "findings": []})
    lock = store / "alt00000001.lock"
    lock.write_text("", encoding="utf-8")
    stale = time.time() - 90000  # 25 h — aelter als max_age_days=1
    os.utime(old, (stale, stale))

    persistence.cleanup_old_sessions(max_sessions=10, max_age_days=1)

    assert not old.exists()
    assert not lock.exists()


def test_cleanup_removes_stale_tmp_but_keeps_fresh(store):
    stale_tmp = store / ".alt00000002.json.abc.tmp"
    stale_tmp.write_text("{}", encoding="utf-8")
    old = time.time() - 7200
    os.utime(stale_tmp, (old, old))

    fresh_tmp = store / ".frisch.json.def.tmp"
    fresh_tmp.write_text("{}", encoding="utf-8")

    persistence.cleanup_old_sessions(max_sessions=10, max_age_days=1)

    assert not stale_tmp.exists()
    assert fresh_tmp.exists()


# ---------------------------------------------------------------------------
# S1-05: Pattern-Validierung und Update
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("payload", [
    {"name": 123, "scan_type": "grep", "scan_query": "x"},
    {"name": "ok", "scan_type": 7, "scan_query": "x"},
    {"name": "ok", "scan_type": "grep", "scan_query": 42},
    {"name": "ok", "scan_type": "grep", "scan_query": "x", "severity": 5},
])
def test_invalid_pattern_types_raise_value_error(pattern_store, payload):
    with pytest.raises(ValueError):
        patterns_mod.save_custom_pattern(payload)


def test_pattern_update_does_not_wipe_metadata(pattern_store):
    pid = patterns_mod.save_custom_pattern({
        "name": "Mein Muster", "scan_type": "grep", "scan_query": "foo",
        "description": "wichtige Beschreibung", "severity": "P1",
        "tags": ["wichtig"],
    })

    # Zweiter Save desselben Musters mit leeren Tool-Defaults
    again = patterns_mod.save_custom_pattern({
        "name": "Mein Muster", "scan_type": "grep", "scan_query": "foo",
        "description": "", "severity": "P1", "tags": [],
    })

    assert again == pid
    stored = json.loads((pattern_store / "custom_patterns.json").read_text(encoding="utf-8"))
    entry = next(e for e in stored if e["pattern_id"] == pid)
    assert entry["description"] == "wichtige Beschreibung"
    assert entry["tags"] == ["wichtig"]
