"""Runde-4-Fixes, Stufe 1: Dokument-Origin, Spalte, Bestandszahl.

R4-21 persist() schreibt jede Domaene ueber replace_origins (ein Origin = ein
      Dokument, kein Append-Log).
R4-22 die Fundstelle traegt eine Spalte; sie gehoert in den Dedupe-Schluessel.
R4-13 der Scan meldet den Bestand, nicht die Zahl der Versuche.
"""
from __future__ import annotations

import json

import pytest

from scout.bughunt.core.model import BugHuntSession, Finding
from scout.shared import memory


class DocStore:
    """Store, der wie fts5_memory Dokument-Origins behandelt."""

    def __init__(self) -> None:
        self.added: list[dict] = []
        self.replaced: list[dict] = []

    def add(self, content, source="manual", origin="", scope="", skill=""):
        self.added.append({"content": content, "origin": origin, "scope": scope})
        return len(self.added)

    def replace_origins(self, mapping, seen=None):
        added = 0
        for origin, items in mapping.items():
            for item in items:
                self.replaced.append({"origin": origin, "content": item["content"],
                                      "scope": item.get("scope", "")})
                added += 1
        return {"added": added, "removed": 0, "superseded": 1, "reactivated": 0}

    def close(self):
        pass


@pytest.mark.parametrize("domain", ["analysis", "bughunt", "research"])
def test_persist_uses_document_origin_for_every_domain(domain):
    store = DocStore()
    assert memory.persist(domain, {"session_id": "s1", "findings_count": 2}, store=store) is True
    assert store.added == []
    assert len(store.replaced) == 1
    assert store.replaced[0]["origin"] == f"scout/{domain}/s1"
    assert store.replaced[0]["scope"] == domain
    # kein Zeitstempel im Payload -> Idempotenz des Stores greift
    assert "created_at" not in json.loads(store.replaced[0]["content"])


def test_same_line_different_column_are_two_findings():
    session = BugHuntSession()
    for column in (5, 40):
        session.add_finding_unique(Finding(title="Secret", file="a.py", line=3,
                                           column=column, pattern_id="S020"))
    assert len(session.findings) == 2


def test_same_line_same_column_is_still_a_duplicate():
    session = BugHuntSession()
    first, created = session.add_finding_unique(
        Finding(title="Secret", file="a.py", line=3, column=5, pattern_id="S020"))
    second, created_again = session.add_finding_unique(
        Finding(title="Secret", file="a.py", line=3, column=5, pattern_id="S020"))
    assert created is True
    assert created_again is False
    assert first == second
    assert len(session.findings) == 1


def test_legacy_findings_without_column_still_deduplicate():
    session = BugHuntSession()
    session.findings.append({"id": "old1", "title": "Secret", "file": "a.py",
                             "line": 3, "pattern_id": "S020", "status": "open"})
    _, created = session.add_finding_unique(
        Finding(title="Secret", file="a.py", line=3, column=0, pattern_id="S020"))
    assert created is False


def test_legacy_finding_matches_a_new_finding_with_real_column():
    """Review-Befund 1: Spalte 0 ist Wildcard, sonst dupliziert der Re-Scan."""
    session = BugHuntSession()
    session.findings.append({"id": "old1", "title": "Secret", "file": "a.py",
                             "line": 3, "pattern_id": "S020", "status": "open"})
    _, created = session.add_finding_unique(
        Finding(title="Secret", file="a.py", line=3, column=11, pattern_id="S020"))
    assert created is False
    assert len(session.findings) == 1


def test_persist_replaces_open_with_closed_on_a_real_store(tmp_path):
    """R4-21 Regressionstest auf dem echten Store (nicht auf einem Fake)."""
    from fts5_memory.store import Store

    store = Store(db_path=str(tmp_path / "memory.db"))
    try:
        assert memory.persist("bughunt", {"session_id": "probe-r4", "status": "open"},
                              store=store) is True
        assert memory.persist("bughunt", {"session_id": "probe-r4", "status": "closed"},
                              store=store) is True
        hits = store.search("probe-r4", limit=10, scope="bughunt")
        statuses = [json.loads(h["content"]).get("status") for h in hits]
        assert statuses == ["closed"], statuses
    finally:
        store.close()


def test_regex_scan_reports_column():
    import tempfile
    from pathlib import Path

    from scout.shared.regex_scan import regex_batch

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "x.py"
        target.write_text("assert a; assert b\n", encoding="utf-8")
        result = regex_batch([{"pattern_id": "C011", "scan_query": r"\bassert\b"}], str(target))
    hits = result["C011"]
    assert [h["column"] for h in hits] == [1, 11]


def test_scan_counts_created_findings_not_attempts(monkeypatch):
    """R4-13: ein Re-Scan meldet 0 erfasste Findings und die Dubletten daneben."""
    from scout.bughunt import bughunt_core as core
    from scout.bughunt.tools.scan import _add_auto_findings

    monkeypatch.setattr(core, "save_session", lambda s: None)

    session = BugHuntSession(project="/tmp")
    payload = {"auto_findings": [
        {"title": "Secret", "severity": "P0", "file": "a.py", "line": 1, "pattern_id": "S020"},
        {"title": "Secret", "severity": "P0", "file": "a.py", "line": 1, "pattern_id": "S020"},
    ], "manual_instructions": []}

    added, duplicates = _add_auto_findings(session, payload, core)
    assert len(added) == 2          # zwei Versuche
    assert duplicates == 1          # davon eine Dublette
    assert len(session.findings) == 1
