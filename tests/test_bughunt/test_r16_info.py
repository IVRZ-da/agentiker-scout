"""R16-27/28/32/34: INFO-Befunde aus Runde 16.

* ``scan_query=None`` -> ValueError (nicht AttributeError)
* Backup meldet nicht "nicht gesichert", wenn nichts zu sichern ist
* ``research_status`` ohne Status -> "unknown" statt null
* architecture nennt ``depth_requested`` statt still zu kappen
"""
from __future__ import annotations

import json

from scout.analysis.tools import arch_deadcode
from scout.bughunt.core import patterns as bpat
from scout.shared import patterns as sp


def test_scan_query_none_does_not_crash(tmp_path, monkeypatch):
    """R16-27: fuer Nicht-grep-Typen ist None erlaubt — kein AttributeError."""
    monkeypatch.setattr(bpat, "CUSTOM_PATTERNS_FILE", tmp_path / "c.json")
    pid = bpat.save_custom_pattern({"name": "n", "scan_type": "code_duplicates",
                                    "scan_query": None})
    assert pid.startswith("CUSTOM_")


def test_backup_without_file_is_silent(monkeypatch, tmp_path, caplog):
    missing = tmp_path / "nope.json"
    monkeypatch.setattr(bpat, "CUSTOM_PATTERNS_FILE", missing)
    bpat._backup_corrupt_patterns()
    assert not any("nicht gesichert" in r.getMessage() for r in caplog.records)


def test_architecture_reports_requested_depth(monkeypatch, tmp_path):
    monkeypatch.setattr(arch_deadcode, "_parallel_dispatch",
                        lambda calls: {c["key"]: {"ok": 1} for c in calls})
    monkeypatch.setattr(arch_deadcode, "_persist_analysis", lambda *a, **k: None)
    monkeypatch.setattr(arch_deadcode, "_try_create_plan_follow_plan",
                        lambda *a, **k: None)
    monkeypatch.setattr(arch_deadcode, "_try_create_bughunt_finding",
                        lambda **k: None)
    (tmp_path / "a.py").write_text("x = 1\n")
    data = json.loads(arch_deadcode.analysis_architecture_tool(
        {"path": str(tmp_path), "depth": 5}))
    assert data["depth_requested"] == 5
    assert data["depth"] == 3, "das Schema bewirbt 5, benutzt werden hoechstens 3"


def test_architecture_tolerates_non_integer_depth(monkeypatch, tmp_path):
    monkeypatch.setattr(arch_deadcode, "_parallel_dispatch",
                        lambda calls: {c["key"]: {"ok": 1} for c in calls})
    monkeypatch.setattr(arch_deadcode, "_persist_analysis", lambda *a, **k: None)
    monkeypatch.setattr(arch_deadcode, "_try_create_plan_follow_plan",
                        lambda *a, **k: None)
    monkeypatch.setattr(arch_deadcode, "_try_create_bughunt_finding",
                        lambda **k: None)
    (tmp_path / "a.py").write_text("x = 1\n")
    data = json.loads(arch_deadcode.analysis_architecture_tool(
        {"path": str(tmp_path), "depth": "tief"}))
    assert data["depth_requested"] == 2


def test_research_status_none_becomes_unknown(tmp_path, monkeypatch):
    from scout.research.tools import search as rs

    monkeypatch.setattr(rs, "RESULTS_DIR", tmp_path)
    (tmp_path / "r1.json").write_text(json.dumps(
        {"research_id": "r1", "status": None, "query": "q", "findings": [],
         "sources": []}))
    out = rs.research_status({"research_id": "r1"})
    parsed = json.loads(out) if isinstance(out, str) else out
    assert parsed.get("status") == "unknown", parsed


# ── R16-30/31: Docstring-Vertraege ─────────────────────────────────────


def test_save_pattern_documents_duplicate_contract():
    doc = sp.save_pattern.__doc__ or ""
    assert "Duplikat" in doc or "Duplikate" in doc
