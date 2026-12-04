"""Runde-4-Fix Stufe 5: Rest und Vertrag.

R4-01 evidence ist ein eigener Parameter.
R4-02 die Hooks verstehen den Dispatcher-Namen plus op.
R4-03 (Glob) siehe Stufe 4; R4-04 Cap auf automatische Findings.
R4-05 gemergtes Schema behaelt ein eindeutiges Enum.
R4-09 (Preset) siehe Stufe 4; R4-14 list-Zaehlungen folgen dem Filter.
R4-20 javascript hat Patterns; R4-25 format=text; R4-26 interval-Aliase.
R4-27 load_session prueft die Form; R4-29 Serialisieren im try.
"""
from __future__ import annotations

import json

import pytest

from scout import namespaces
from scout.bughunt import bughunt_core as core
from scout.bughunt.core.model import BugHuntSession
from scout.bughunt.tools import session as session_tools
from scout.shared import memory, patterns, tool_registry


@pytest.fixture()
def fake_session(monkeypatch):
    session = BugHuntSession(project="/tmp/r4")
    monkeypatch.setattr(core, "load_session", lambda sid: session)
    monkeypatch.setattr(core, "save_session", lambda s: None)
    monkeypatch.setattr(session_tools.base, "_get_core", lambda: core)
    return session


def test_finding_keeps_evidence_separate(fake_session):
    out = json.loads(session_tools.bug_hunt_finding({
        "session_id": "sid", "title": "T", "description": "BESCHREIBUNG",
        "evidence": "beweis-zeile"}))
    assert out["created"] is True
    finding = fake_session.findings[0]
    assert finding["description"] == "BESCHREIBUNG"
    assert finding["evidence"] == "beweis-zeile"


def test_finding_falls_back_to_description(fake_session):
    session_tools.bug_hunt_finding({"session_id": "sid", "title": "T2", "description": "nur-desc"})
    assert fake_session.findings[0]["evidence"] == "nur-desc"


def test_bughunt_hook_resolves_dispatcher_name():
    """R4-02: der Hook sieht im Default `bughunt` + op, nicht `bug_hunt_*`."""
    from scout.bughunt.bughunt_hooks import _dispatcher_tool_name

    assert _dispatcher_tool_name("bughunt", {"op": "scan"}) == "bug_hunt_scan"
    assert _dispatcher_tool_name("bughunt", {"op": "finding"}) == "bug_hunt_finding"
    assert _dispatcher_tool_name("bughunt", {}) == "bughunt"
    assert _dispatcher_tool_name("bug_hunt_scan", {"op": "scan"}) == "bug_hunt_scan"


def test_merged_schema_keeps_single_enum():
    catalog = {"bughunt": tool_registry.collect(("bughunt",))}
    spec = namespaces.build_dispatcher("bughunt", catalog["bughunt"], lambda t: None)
    props = spec["schema"]["parameters"]["properties"]
    assert props["category"]["enum"] == sorted(core.FINDING_CATEGORIES)


def test_list_counts_follow_filter(fake_session):
    for title, sev in (("A", "P0"), ("B", "P0"), ("C", "P2")):
        core.Finding(title=title, severity=sev, file=f"{title}.py", line=1)
        fake_session.add_finding_unique(core.Finding(title=title, severity=sev,
                                                     file=f"{title}.py", line=1))
    fake_session.findings[0]["status"] = "false_positive"
    out = json.loads(session_tools.bug_hunt_list({"session_id": "sid", "status": "open"}))
    assert out["count"] == 2
    assert out["counts_by_severity"]["P0"] == 1
    assert out["counts_by_severity"]["P2"] == 1


def test_javascript_has_patterns(tmp_path, monkeypatch):
    """``javascript`` muss Patterns sehen — mit Fixture-Store, nicht $HOME.

    R11-05: der Test las den globalen Store unter ``~/.hermes/patterns``.
    Dort liegen 315 ts/tsx-Patterns und 0 js-Patterns, also war der Test auf
    jedem normalen Host rot und nur zufaellig gruen. Jetzt deterministisch.
    """
    store = tmp_path / "shared_patterns.json"
    store.write_text(json.dumps([
        {"pattern_id": "P001", "name": "JS-X", "scan_file_glob": "**/*.js"},
        {"pattern_id": "P002", "name": "PY-X", "scan_file_glob": "**/*.py"},
    ]), encoding="utf-8")
    monkeypatch.setattr(patterns, "PATTERNS_DIR", tmp_path)
    monkeypatch.setattr(patterns, "SHARED_PATTERNS_FILE", store)

    assert [p["pattern_id"] for p in patterns.get_patterns_for_analysis("javascript")] == ["P001"]
    assert [p["pattern_id"] for p in patterns.get_patterns_for_analysis("python")] == ["P002"]


def test_javascript_inherits_ts_globs(monkeypatch, tmp_path):
    """R11-06: JS/TS-Familie — ein ts/tsx-Pattern gilt auch fuer javascript."""
    store = tmp_path / "shared_patterns.json"
    store.write_text(json.dumps([
        {"pattern_id": "P001", "name": "TS-X", "scan_file_glob": "**/*.{ts,tsx}"},
    ]), encoding="utf-8")
    monkeypatch.setattr(patterns, "PATTERNS_DIR", tmp_path)
    monkeypatch.setattr(patterns, "SHARED_PATTERNS_FILE", store)

    assert len(patterns.get_patterns_for_analysis("javascript")) == 1


def test_load_session_rejects_wrong_shape(tmp_path, monkeypatch):
    from scout.bughunt.core import persistence

    (tmp_path / "bad.json").write_text("[]", encoding="utf-8")
    (tmp_path / "bad2.json").write_text('{"findings": null}', encoding="utf-8")
    monkeypatch.setattr(persistence, "SESSIONS_DIR", tmp_path)
    assert persistence.load_session("bad") is None
    assert persistence.load_session("bad2") is None


def test_auto_findings_are_capped(fake_session, monkeypatch):
    from scout.bughunt.tools.scan import MAX_AUTO_FINDINGS, _add_auto_findings

    monkeypatch.setattr(core, "save_session", lambda s: None)
    payload = {"auto_findings": [
        {"title": f"F{i}", "severity": "P2", "file": "a.py", "line": i, "column": 1,
         "pattern_id": "X"} for i in range(MAX_AUTO_FINDINGS + 25)
    ]}
    added, duplicates = _add_auto_findings(fake_session, payload, core)
    assert len(added) == MAX_AUTO_FINDINGS
    assert duplicates == 0
    assert len(fake_session.findings) == MAX_AUTO_FINDINGS


class CountingStore:
    def __init__(self):
        self.closed = 0

    def replace_origins(self, mapping, seen=None):
        return {"added": 1}

    def close(self):
        self.closed += 1


def test_persist_closes_store_on_unserializable_payload(monkeypatch):
    store = CountingStore()
    # eigener Store: der finally-Zweig muss schliessen (R4-29)
    monkeypatch.setattr(memory, "_open_store", lambda read_only=False: store)
    assert memory.persist("bughunt", {"bad": {1, 2}}) is False
    assert store.closed == 1


def test_research_export_all_accepts_text():
    from scout.research.tools.export import research_export_all

    out = json.loads(research_export_all({"format": "text"}))
    assert out.get("status") in (None, "ok") or "format" in out
    assert "muss" not in json.dumps(out)
