"""R14-09 + R14-31: analysis-Vertraege (Status bei Totalausfall, Listen-Findings)."""
from __future__ import annotations

import json

from scout.analysis.analysis_tools import analysis_performance_tool, analysis_report_tool


def test_performance_total_failure_is_not_ok(tmp_path):
    """Ohne code_intel-Host antwortet keine Sektion — das darf nicht "ok" sein."""
    (tmp_path / "a.py").write_text("print('x')\n", encoding="utf-8")
    out = json.loads(analysis_performance_tool({"path": str(tmp_path), "persist": False}))

    assert out["summary"]["sections_completed"] == 0
    assert out["status"] == "error", out.get("status")
    assert out["ok"] is False
    assert out["degraded"] is True
    assert "keine Sektion" in out["message"]


def test_report_accepts_findings_list():
    """R14-31: das Schema erlaubt jetzt eine Liste; len() darf nicht Zeichen zaehlen."""
    out = json.loads(analysis_report_tool({
        "scope": "test",
        "findings": [{"title": "a"}, {"title": "b"}],
        "persist": False,
    }))
    assert out["summary"]["finding_count"] == 2
    assert out["findings"] == {"items": [{"title": "a"}, {"title": "b"}]}


def test_report_still_accepts_findings_object():
    out = json.loads(analysis_report_tool({
        "scope": "test",
        "findings": {"key": "value"},
        "persist": False,
    }))
    assert out["summary"]["finding_count"] == 1
    assert out["findings"] == {"key": "value"}


def test_report_schema_advertises_both_types():
    from scout.analysis.tools.schemas import ANALYSIS_REPORT_SCHEMA

    declared = ANALYSIS_REPORT_SCHEMA["parameters"]["properties"]["findings"]["type"]
    assert set(declared) == {"object", "array"}
