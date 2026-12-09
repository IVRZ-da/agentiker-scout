"""R16-04: Review erfindet keine Null-Sektionen mehr.

Gemessen vor dem Fix: fiel ``diff_analysis`` aus und ``review_assistant``
antwortete, stand ``status=ok``, ``degraded=False``, ``diff_overview`` =
{0,0,0} und die Summary behauptete "0 Dateien | +0 -0".
"""
from __future__ import annotations

import json

from scout.analysis.tools import review as rev


def _run(monkeypatch, ctx, tmp_path):
    monkeypatch.setattr(rev, "_parallel_dispatch", lambda calls: ctx)
    out = rev.analysis_review_tool({
        "path": str(tmp_path), "base": "main", "head": "HEAD",
        "include_security": True,
    })
    return json.loads(out)


def test_partial_failure_is_not_a_success(monkeypatch, tmp_path):
    d = _run(monkeypatch, {
        "review_assistant": {"summary": "3 Befunde"},
        "diff_analysis_error": "code_intel nicht erreichbar",
    }, tmp_path)

    assert d["status"] == "partial"
    assert d["degraded"] is True
    assert d["sections_completed"] == 1
    assert d["sections_requested"] == 3
    assert "diff_overview" not in d["sections"], d["sections"]
    assert "review_summary" in d["sections"]
    assert "0 Dateien" not in d["summary"]
    assert "ausgefallen" in d["summary"]


def test_diff_failure_does_not_invent_zeros(monkeypatch, tmp_path):
    d = _run(monkeypatch, {
        "review_assistant": {"summary": "x"},
        "diff_analysis_error": "boom",
    }, tmp_path)
    assert "diff_overview" not in d["sections"]


def test_complete_run_keeps_numbers(monkeypatch, tmp_path):
    d = _run(monkeypatch, {
        "review_assistant": {"summary": "ok"},
        "diff_analysis": {"changed_files": 4, "insertions": 11, "deletions": 2},
        "security_scan": {"findings": [{"x": 1}, {"x": 2}]},
    }, tmp_path)

    assert d["status"] == "ok"
    assert d["degraded"] is False
    assert d["sections"]["diff_overview"] == {
        "changed_files": 4, "insertions": 11, "deletions": 2}
    assert d["sections"]["security"] == {"total_findings": 2}
    assert "4 Dateien | +11 -2" in d["summary"]


def test_total_failure_stays_error(monkeypatch, tmp_path):
    d = _run(monkeypatch, {"diff_analysis_error": "x", "review_assistant_error": "y",
                           "security_scan_error": "z"}, tmp_path)
    assert d["status"] == "error"
    assert d["ok"] is False


def test_empty_summary_is_not_fabricated(monkeypatch, tmp_path):
    d = _run(monkeypatch, {"review_assistant": {}}, tmp_path)
    assert "review_summary" not in d["sections"]
