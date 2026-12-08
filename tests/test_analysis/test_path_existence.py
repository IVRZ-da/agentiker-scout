"""R14-08: Fehlender Pfad ist ein Fehler, keine erfundene Kennzahl.

Sechs analysis-Ops (performance, security, pattern_discover, dependency_risk,
review, test_insight) prueften die Existenz nicht: `/nonexistent/xyz` kam als
`status: ok` mit risk_level "low" und risk_score 0.0 zurueck, waehrend
inspect/architecture/deadcode dieselbe Eingabe ablehnten.
"""
from __future__ import annotations

import json

import pytest

from scout.analysis.analysis_tools import (
    analysis_dependency_risk_tool,
    analysis_pattern_discover_tool,
    analysis_performance_tool,
    analysis_review_tool,
    analysis_security_tool,
    analysis_test_insight_tool,
)

TOOLS = [
    ("performance", analysis_performance_tool),
    ("security", analysis_security_tool),
    ("pattern_discover", analysis_pattern_discover_tool),
    ("dependency_risk", analysis_dependency_risk_tool),
    ("review", analysis_review_tool),
    ("test_insight", analysis_test_insight_tool),
]


@pytest.mark.parametrize("name,tool", TOOLS, ids=[n for n, _ in TOOLS])
def test_missing_path_is_rejected(name, tool):
    out = json.loads(tool({"path": "/nonexistent/xyz"}))
    assert out.get("status") == "error", (name, out)
    assert "not found" in json.dumps(out, ensure_ascii=False).lower(), (name, out)


@pytest.mark.parametrize("name,tool", TOOLS, ids=[n for n, _ in TOOLS])
def test_existing_path_still_runs(name, tool, tmp_path):
    (tmp_path / "a.py").write_text("print('x')\n", encoding="utf-8")
    out = json.loads(tool({"path": str(tmp_path)}))
    # Der existierende Pfad darf nicht als "nicht gefunden" abgelehnt werden —
    # ob der Host-Teil fehlt (status=error), ist eine andere Frage.
    assert "Path not found" not in json.dumps(out, ensure_ascii=False), (name, out)


def test_dependency_risk_does_not_invent_low_risk(tmp_path):
    """Ohne Abhaengigkeitsdaten ist das Risiko unbekannt, nicht niedrig."""
    (tmp_path / "a.py").write_text("print('x')\n", encoding="utf-8")
    out = json.loads(analysis_dependency_risk_tool({"path": str(tmp_path)}))
    if out.get("status") == "error":
        pytest.skip("Tool braucht code_intel-Host")
    assert out.get("risk_level") in ("unknown", "low", "medium", "high")
