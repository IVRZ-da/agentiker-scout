"""R15-02/03/06: analysis meldet Ausfaelle als Ausfall, nicht als "ok".

- perf_sec: Dispatch wirft -> status=error (vorher ok, weil sections_completed
  erst im Erfolgszweig gesetzt wurde und ``None == 0`` False ist)
- review: Totalausfall -> status=error (vorher "0 Dateien | +0 -0")
- security: kaputter Pattern-Store -> status=partial + degraded
"""
from __future__ import annotations

import json

from scout.analysis.analysis_tools import (
    analysis_performance_tool,
    analysis_review_tool,
    analysis_security_tool,
)
from scout.analysis.tools import base as an_base
from scout.analysis.tools import perf_sec as ps


def _d(x):
    return x if isinstance(x, dict) else json.loads(x)


def test_performance_dispatch_exception_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setattr(ps, "_parallel_dispatch",
                        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("kaputt")))
    res = _d(analysis_performance_tool({"path": str(tmp_path), "persist": False}))

    assert res["status"] == "error"
    assert res["ok"] is False
    assert res["degraded"] is True
    assert "findings" in res


def test_performance_reports_findings_key_always(monkeypatch, tmp_path):
    """R15-13: der findings-Key gehoert auch ohne Hotspots zum Vertrag."""
    monkeypatch.setattr(ps, "_parallel_dispatch",
                        lambda calls: {"metrics": {"lines": 3, "files": 1}})
    res = _d(analysis_performance_tool({"path": str(tmp_path), "persist": False}))

    assert res["status"] == "ok"
    assert "findings" in res


def test_review_without_any_section_is_an_error(tmp_path):
    res = _d(analysis_review_tool({"path": str(tmp_path), "base": "HEAD",
                                   "head": "HEAD", "persist": False}))

    assert res["status"] == "error"
    assert res["ok"] is False
    assert res["degraded"] is True
    assert res["sections_completed"] == 0


def test_review_without_security_does_not_claim_zero_findings(tmp_path):
    """R15-09: include_security=false darf keine Security-Sektion erfinden."""
    res = _d(analysis_review_tool({"path": str(tmp_path), "base": "HEAD",
                                   "head": "HEAD", "include_security": False,
                                   "persist": False}))
    assert "security" not in res["sections"]
    assert "Security:" not in res["summary"]


def test_security_with_corrupt_store_is_partial(monkeypatch, tmp_path):
    (tmp_path / "s.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(an_base, "_run_shared_pattern_scans", lambda path, **kw: {
        "pattern_store_error": "Store korrupt", "incomplete": True,
        "patterns_scanned": 0, "pattern_matches": {},
    })
    res = _d(analysis_security_tool({"path": str(tmp_path), "persist": False}))

    assert res["status"] == "partial"
    assert res["degraded"] is True
    assert res["summary"]["pattern_store_error"] == "Store korrupt"
