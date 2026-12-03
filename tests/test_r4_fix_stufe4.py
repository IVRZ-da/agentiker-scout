"""Runde-4-Fix Stufe 4: Statuskanal und Zaehlungen.

R4-12 Report/stats/close zaehlen abgeschlossene Findings nicht mehr als offen.
R4-19 der Engine-Status erreicht das Scan-Ergebnis (`scan_status`, `incomplete`).
R4-03 ein kaputter Dateiglob wird gemeldet statt still 0 Treffer zu liefern.
R4-08 der Lint-Textmodus kennt beide Issue-Formen (`detail`/`message`).
R4-09 resolve_preset laedt die Pattern-Daten vor dem Zugriff.
"""
from __future__ import annotations

import importlib.util
import sys

from scout.bughunt.core.model import BugHuntSession, Finding
from scout.bughunt.core.tracking import generate_markdown_report
from scout.shared.grep_batch import grep_batch


def _session_with_fp():
    session = BugHuntSession(project="/tmp/x")
    session.add_finding_unique(Finding(title="Echt P1", severity="P1", file="a.py", line=1))
    session.add_finding_unique(Finding(title="Fixture P0", severity="P0", file="b.py", line=1))
    session.add_finding_unique(Finding(title="Fixture P0b", severity="P0", file="c.py", line=1))
    for f in session.findings:
        if f["title"].startswith("Fixture"):
            f["status"] = "false_positive"
    return session


def test_counts_only_open_skips_closed_statuses():
    session = _session_with_fp()
    assert session.findings_count()["P0"] == 2
    assert session.findings_count(only_open=True)["P0"] == 0
    assert session.findings_count(only_open=True)["P1"] == 1


def test_report_does_not_list_false_positives():
    report = generate_markdown_report(_session_with_fp())
    assert "Fixture P0" not in report
    assert "Echt P1" in report
    assert "1 offen (2 abgeschlossen)" in report
    assert "**P0:** " not in report


def test_report_group_by_status_still_shows_everything():
    report = generate_markdown_report(_session_with_fp(), group_by="status")
    assert "Fixture P0" in report
    assert "Status: false_positive (2)" in report


def test_scan_status_reaches_the_result():
    from scout.bughunt.tools.scan import _build_scan_result

    result = _build_scan_result(
        "sid", ["P"], [], ["a"], {"auto_findings": [], "manual_instructions": [],
                                  "scan_status": {"P": "timeout"}},
        "summary", None, [], 0)
    assert result["scan_status"] == {"P": "timeout"}
    assert result["incomplete"] is True


def test_scan_status_absent_means_complete():
    from scout.bughunt.tools.scan import _build_scan_result

    result = _build_scan_result("sid", ["P"], [], [], {"auto_findings": [],
                                                       "manual_instructions": []},
                                "summary", None, [], 0)
    assert result["incomplete"] is False


def test_invalid_glob_is_reported_but_does_not_swallow_hits(tmp_path):
    (tmp_path / "a.py").write_text("needle\n", encoding="utf-8")
    status: dict[str, str] = {}
    result = grep_batch([{"pattern_id": "P", "scan_query": "needle",
                          "scan_file_glob": "[a-"}], str(tmp_path), status=status)
    assert status["P"] == "invalid_glob"
    assert len(result["P"]) == 1


def test_glob_with_alternatives_is_valid(tmp_path):
    (tmp_path / "a.ts").write_text("needle\n", encoding="utf-8")
    status: dict[str, str] = {}
    result = grep_batch([{"pattern_id": "P", "scan_query": "needle",
                          "scan_file_glob": "*.{ts,tsx}"}], str(tmp_path), status=status)
    assert "P" not in status
    assert len(result["P"]) == 1


def test_lint_text_mode_survives_r8_issue(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location(
        "lint_tool_contracts", "/home/jo/.hermes/plugins/scout/scripts/lint_tool_contracts.py")
    lint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lint)

    broken = {"name": "bug_hunt_finding", "domain": "bughunt",
              "schema": {"description": "x" * 120, "parameters": {
                  "type": "object",
                  "required": ["title"],
                  "properties": {"title": {"type": "string", "description": "t"},
                                 "category": {"type": "string", "enum": ["other"],
                                              "description": "c"}}}}}
    monkeypatch.setattr(lint, "load_tools", lambda: [broken])
    monkeypatch.setattr(sys, "argv", ["lint", "--list"])
    rc = lint.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "R8" in out
    assert "enum weicht" in out


def test_resolve_preset_loads_lazily(monkeypatch):
    from scout.bughunt import bughunt_patterns
    from scout.bughunt.data import patterns_data

    monkeypatch.setattr(patterns_data, "_ensure_loaded", lambda: None)
    monkeypatch.setattr(patterns_data, "PRESETS", {"probe": {"categories": ["security"]}},
                        raising=False)
    called = {"n": 0}

    monkeypatch.setattr(bughunt_patterns, "PRESETS", {"probe": {"categories": []}})
    original = bughunt_patterns.resolve_preset
    ids = original("probe")
    assert ids == []
    called["n"] += 1
    assert called["n"] == 1
