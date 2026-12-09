"""R15-10/11/12/14: Report-Kennzahlen und Persistenz-Metadaten.

- recommendations wurde vorher zeichenweise gezaehlt (String -> 10)
- finding_count zaehlte bei Objekt-Payload die Schluessel statt der Funde
- die Persistenz bekam scope/findings/recommendations, _build_summary_line
  kennt keines davon -> leere summary und leerer path
- ein gescheiterter performance-Lauf landete als saubere Analyse im Memory
"""
from __future__ import annotations

import json

from scout.analysis.tools import base as an_base
from scout.analysis.tools import perf_sec as ps
from scout.analysis.tools.report import _finding_count, analysis_report_tool


def _d(x):
    return x if isinstance(x, dict) else json.loads(x)


def test_finding_count_counts_list_values():
    assert _finding_count({"items": [1, 2, 3]}) == 3
    assert _finding_count({"critical": [1, 2], "high": [3]}) == 3
    assert _finding_count({"hot_path_count": 2, "hotspots": []}) == 2
    assert _finding_count({"a": 1, "b": 2}) == 2


def test_recommendations_string_is_normalised():
    res = _d(analysis_report_tool({"scope": "x", "findings": {},
                                   "recommendations": "kein Array",
                                   "persist": False}))
    assert res["recommendations"] == ["kein Array"]
    assert res["summary"]["recommendation_count"] == 1


def test_recommendations_non_list_becomes_empty():
    res = _d(analysis_report_tool({"scope": "x", "recommendations": 42,
                                   "persist": False}))
    assert res["recommendations"] == []
    assert res["summary"]["recommendation_count"] == 0


def test_report_persist_has_path_and_count(monkeypatch):
    seen: dict = {}

    def fake_persist(intent, report, metadata):
        seen.update({"intent": intent, "metadata": metadata})

    monkeypatch.setattr(an_base, "_persist_analysis", fake_persist)
    import scout.analysis.tools.report as rep
    monkeypatch.setattr(rep, "_persist_analysis", fake_persist)

    analysis_report_tool({"scope": "mein-scope",
                          "findings": {"items": [1, 2]}, "persist": True})

    assert seen["metadata"]["path"] == "mein-scope"
    assert seen["metadata"]["finding_count"] == 2


def test_failed_performance_run_is_persisted_as_error(monkeypatch, tmp_path):
    monkeypatch.setattr(ps, "_parallel_dispatch",
                        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("kaputt")))
    seen: dict = {}
    monkeypatch.setattr(ps, "_persist_analysis",
                        lambda intent, report, metadata: seen.update(metadata))

    _d(ps.analysis_performance_tool({"path": str(tmp_path), "persist": True}))

    assert seen.get("status") == "error"
