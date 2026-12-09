"""R16-15/16/17/19/24: Zaehler, Dedupe und Persistenz-Metadaten.

* ``_finding_count`` zaehlt leere Kategorien als 0 und summiert Listen
  (``items`` verdraengt die Kategorien nicht mehr)
* die Scan-Summary nennt gespeicherte Findings und den Cap-Verwurf
* die Titeldublette ist die Fundstelle (Titel + Datei + Zeile), auch im Lauf
* Gegenprobe-/Dubletten-Verwurf wird geloggt
* ``analysis_report`` ohne scope schreibt keinen leeren path
"""
from __future__ import annotations

import json
import logging
from types import SimpleNamespace

import pytest

from scout.analysis.tools import base as abase
from scout.analysis.tools.report import _finding_count, analysis_report_tool
from scout.bughunt import bughunt_hooks
from scout.bughunt.bughunt_scanrunner import get_scan_summary

# ── R16-19: Fundzahl ───────────────────────────────────────────────────


@pytest.mark.parametrize("findings,expected", [
    ({}, 0),
    ({"critical": [], "high": []}, 0),
    ({"critical": [1], "high": [1, 2]}, 3),
    ({"items": [1], "critical": [1, 2, 3, 4]}, 5),
    ({"status": "ok"}, 1),
])
def test_finding_count(findings, expected):
    assert _finding_count(findings) == expected


def test_report_persists_without_empty_path(monkeypatch):
    captured = {}
    monkeypatch.setattr(abase, "_persist_analysis",
                        lambda intent, report, meta: captured.update(meta))
    monkeypatch.setattr(
        "scout.analysis.tools.report._persist_analysis",
        lambda intent, report, meta: captured.update(meta), raising=False)
    data = json.loads(analysis_report_tool({"findings": {"critical": [1]}}))
    assert data["status"] == "ok"
    if "path" in captured:
        assert captured["path"] != "", "R16-24: kein leerer path in der Historie"


# ── R16-16: Summary ────────────────────────────────────────────────────


def test_summary_reports_created_count_and_cap():
    summary = get_scan_summary({
        "auto_findings": [{"severity": "P0"}, {"severity": "P3"}],
        "created_count": 1,
        "cap_dropped": {"count": 3},
        "manual_instructions": [], "scan_notes": [],
    })
    assert "1 automatische Findings" in summary
    assert "2 Kandidaten" in summary
    assert "3 Kandidat" in summary


def test_summary_without_created_count_keeps_old_wording():
    summary = get_scan_summary({"auto_findings": [{"severity": "P0"}],
                                "manual_instructions": [], "scan_notes": []})
    assert "1 automatische Treffer" in summary


# ── R16-17 + R16-15: Dedupe und Log ────────────────────────────────────


class _NoCache(dict):
    def get(self, key, default=None):
        return 0

    def __setitem__(self, key, value):
        pass


class _Session:
    """Minimal-Session wie im Hook erwartet (to_dict haengt save_session)."""

    scope = "auto"
    status = "open"

    def __init__(self, project):
        self.session_id = "s1"
        self.project = project
        self.findings = []

    def add_finding(self, f):
        self.findings.append(f)

    def to_dict(self):
        return {"session_id": self.session_id, "project": self.project,
                "scope": self.scope, "status": self.status}


def _run_security_hook(monkeypatch, tmp_path, findings):
    import scout.bughunt.bughunt_core as bc

    state = _Session(str(tmp_path))
    monkeypatch.setattr(bc, "list_sessions", lambda: [state.to_dict()])
    monkeypatch.setattr(bc, "load_session", lambda sid: state)
    monkeypatch.setattr(bc, "save_session", lambda s: None)
    monkeypatch.setattr(bc, "get_tracker", lambda: SimpleNamespace(
        active_session_id=state.session_id, is_active=lambda: True,
        start=lambda sid: None))
    monkeypatch.setattr(bughunt_hooks, "_AUTO_FINDING_CACHE", _NoCache())
    monkeypatch.setattr(bughunt_hooks, "_same_project", lambda a, b: True)
    payload = json.dumps({"status": "ok", "findings": {"security": findings}})
    stats = bughunt_hooks._auto_create_findings_from_security(
        payload, {"path": str(tmp_path)})
    return stats, state


def test_same_title_in_other_file_is_kept(monkeypatch, tmp_path):
    findings = [
        {"severity": "HIGH", "title": "Fund A", "file": "a.py", "line": 2, "rule": "X"},
        {"severity": "HIGH", "title": "Fund A", "file": "b.py", "line": 2, "rule": "X"},
    ]
    stats, state = _run_security_hook(monkeypatch, tmp_path, findings)
    assert stats["added"] == 2, stats
    assert stats["duplicate_title"] == 0


def test_same_title_same_line_twice_is_one(monkeypatch, tmp_path):
    findings = [
        {"severity": "HIGH", "title": "Fund A", "file": "a.py", "line": 2, "rule": "X"},
        {"severity": "HIGH", "title": "Fund A", "file": "a.py", "line": 2, "rule": "X"},
    ]
    stats, state = _run_security_hook(monkeypatch, tmp_path, findings)
    assert stats["added"] == 1, stats
    assert stats["duplicate_title"] == 1
    assert stats["added"] + stats["duplicate_title"] == stats["candidates"]


def test_duplicate_counter_is_logged(monkeypatch, tmp_path, caplog):
    findings = [
        {"severity": "HIGH", "title": "Fund A", "file": "a.py", "line": 2, "rule": "X"},
        {"severity": "HIGH", "title": "Fund A", "file": "a.py", "line": 2, "rule": "X"},
    ]
    with caplog.at_level(logging.INFO, logger="scout.bughunt"):
        _run_security_hook(monkeypatch, tmp_path, findings)
    assert any("Titeldublette" in r.getMessage() for r in caplog.records)
