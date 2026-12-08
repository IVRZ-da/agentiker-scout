"""R11-Regressionen: Analyse-Vertraege (Fixwelle 1, 0.6.37).

Jeder Test haengt an genau einem Befund aus Bug-Hunt Runde 11:

* R11-01 ``dependency_graph`` bekam ``format="text"`` (code_graph kennt nur
  mermaid|tree|json) und fiel bei jedem Default-Aufruf aus.
* R11-02 ``code_complexity`` braucht bei einem Verzeichnis ``directory=true``.
* R11-03 ``search_by_error`` braucht einen Fehlertext — ohne ``error`` wurde
  die Sektion mit einem Vertragsfehler beerdigt statt uebersprungen.
* R11-10/S3-01 ``sections_completed`` zaehlte ``{"status": "error"}`` als
  erledigt, weil nur der ``_error``-Key bekannt war.
* S3-06 ``response_format=concise`` wurde fuer Ops ohne eigene
  Schema-Property still ignoriert.
* S3-05 ``analysis_framework`` lieferte 59.817 Zeichen (instruction doppelt,
  275 Evidenzen).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
if str(PLUGIN_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT.parent))

from scout.analysis.tools import arch_deadcode, perf_sec  # noqa: E402
from scout.analysis.tools.base import (  # noqa: E402
    _count_completed,
    _section_failed,
)


def _capture_dispatch(monkeypatch, module, sections, resolved="/tmp"):
    """Ersetzt ``_parallel_dispatch`` und liefert die uebergebenen Calls."""
    captured: dict = {}

    def fake(calls, timeout=None):
        captured["calls"] = list(calls)
        return dict(sections)

    monkeypatch.setattr(module, "_parallel_dispatch", fake)
    monkeypatch.setattr(module, "_persist_analysis", lambda *a, **k: None)
    monkeypatch.setattr(module, "_validate_and_resolve_path", lambda p, **kw: (None, resolved))
    if hasattr(module, "_try_create_plan_follow_plan"):
        monkeypatch.setattr(module, "_try_create_plan_follow_plan", lambda *a, **k: None)
    return captured


# ---------------------------------------------------------------------------
# R11-01 / R11-02: Argumente der Sub-Tool-Aufrufe
# ---------------------------------------------------------------------------


def test_architecture_passes_only_supported_graph_formats(monkeypatch, tmp_path):
    captured = _capture_dispatch(
        monkeypatch, arch_deadcode,
        {s: {"status": "ok"} for s in ("workspace", "dependency_graph", "hot_paths")},
    )
    out = arch_deadcode.analysis_architecture_tool({"path": str(tmp_path)})
    assert json.loads(out)["summary"]["sections_completed"] == 3

    dep = next(c for c in captured["calls"] if c["key"] == "dependency_graph")
    assert dep["kwargs"]["format"] in {"mermaid", "tree", "json"}


def test_architecture_keeps_explicit_mermaid(monkeypatch, tmp_path):
    captured = _capture_dispatch(monkeypatch, arch_deadcode, {})
    arch_deadcode.analysis_architecture_tool({"path": str(tmp_path), "format": "mermaid"})
    dep = next(c for c in captured["calls"] if c["key"] == "dependency_graph")
    assert dep["kwargs"]["format"] == "mermaid"


def test_performance_sets_directory_for_folders(monkeypatch, tmp_path):
    captured = _capture_dispatch(
        monkeypatch, perf_sec,
        {"complexity": {"status": "ok"}, "hot_paths": {"status": "ok"},
         "metrics": {"status": "ok"}},
    )
    perf_sec.analysis_performance_tool({"path": str(tmp_path)})

    complexity = next(c for c in captured["calls"] if c["key"] == "complexity")
    assert complexity["kwargs"]["directory"] is True


def test_performance_omits_directory_for_single_file(monkeypatch):
    captured = _capture_dispatch(monkeypatch, perf_sec, {}, resolved=__file__)
    perf_sec.analysis_performance_tool({"path": __file__})

    complexity = next(c for c in captured["calls"] if c["key"] == "complexity")
    assert "directory" not in complexity["kwargs"]


# ---------------------------------------------------------------------------
# R11-03: errors-Sektion
# ---------------------------------------------------------------------------


def test_security_skips_errors_section_without_error_text(monkeypatch, tmp_path):
    calls: list[tuple] = []

    def fake_call(name, timeout=None, **kwargs):
        calls.append((name, kwargs))
        return []

    monkeypatch.setattr(perf_sec, "_call_tool", fake_call)
    monkeypatch.setattr(perf_sec, "_validate_and_resolve_path", lambda p, **kw: (None, str(tmp_path)))
    out = json.loads(perf_sec.analysis_security_tool(
        {"path": str(tmp_path), "kinds": ["errors"]}))

    assert not [c for c in calls if c[0] == "code_search_by_error"]
    skipped = [e for e in out.get("errors", []) if e.get("skipped")]
    assert skipped and "error" in skipped[0]["error"]


def test_security_passes_error_text_to_search_by_error(monkeypatch, tmp_path):
    calls: list[tuple] = []

    def fake_call(name, timeout=None, **kwargs):
        calls.append((name, kwargs))
        return []

    monkeypatch.setattr(perf_sec, "_call_tool", fake_call)
    monkeypatch.setattr(perf_sec, "_validate_and_resolve_path", lambda p, **kw: (None, str(tmp_path)))
    perf_sec.analysis_security_tool(
        {"path": str(tmp_path), "kinds": ["errors"], "error": "ImportError"})

    err_calls = [c for c in calls if c[0] == "code_search_by_error"]
    assert err_calls and err_calls[0][1].get("error") == "ImportError"


def test_security_schema_declares_error():
    from scout.analysis.tools.schemas import ANALYSIS_SECURITY_SCHEMA

    props = ANALYSIS_SECURITY_SCHEMA["parameters"]["properties"]
    assert props["error"]["type"] == "string"


# ---------------------------------------------------------------------------
# R11-10 / S3-01: Sektions-Status
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value,expected", [
    ({"status": "error", "error": "x"}, True),
    ({"status": "ERROR"}, True),
    ({"status": "failed"}, True),
    (None, True),
    ({"status": "ok"}, False),
    ({"cycles": []}, False),
    ("text", False),
])
def test_section_failed(value, expected):
    assert _section_failed(value) is expected


def test_count_completed_ignores_both_error_channels():
    sections = {
        "workspace": {"status": "ok"},
        "dependency_graph": {"status": "error", "error": "vertrag"},
        "hot_paths_error": "timeout after 120s",
        "dispatch_error": "alle 3 Tool-Calls fehlgeschlagen",
    }
    assert _count_completed(sections) == 1


def test_architecture_summary_does_not_count_dead_section(monkeypatch, tmp_path):
    _capture_dispatch(monkeypatch, arch_deadcode, {
        "workspace": {"status": "ok"},
        "dependency_graph": {"status": "error", "error": "format"},
        "hot_paths": {"status": "ok"},
    })
    out = json.loads(arch_deadcode.analysis_architecture_tool({"path": str(tmp_path)}))
    assert out["summary"]["sections_completed"] == 2
    assert out["summary"]["degraded"] is False


# ---------------------------------------------------------------------------
# S3-06: response_format wirkt auch ohne Schema-Property
# ---------------------------------------------------------------------------


def test_wrapper_condenses_without_schema_property():
    from scout import _wrap_response_format

    def handler(args, **kwargs):
        return json.dumps({"items": list(range(20)), "count": 20})

    wrapped = _wrap_response_format(handler, {})
    detailed = wrapped({"response_format": "detailed"})
    concise = wrapped({"response_format": "concise"})
    assert len(concise) < len(detailed)
    assert json.loads(concise)["count"] == 20


def test_wrapper_leaves_plain_calls_untouched():
    from scout import _wrap_response_format

    payload = json.dumps({"items": list(range(20))})
    assert _wrap_response_format(lambda args, **k: payload, {})({}) == payload


# ---------------------------------------------------------------------------
# S3-05: framework-Payload
# ---------------------------------------------------------------------------


def test_framework_payload_is_not_tripled():
    from scout.analysis.tools.framework_query_move import analysis_framework_tool

    out = analysis_framework_tool({"path": str(PLUGIN_ROOT)})
    payload = json.loads(out)

    assert "instruction" not in payload
    assert len(out) < 20000, len(out)
    for entries in payload["profile"]["frameworks"].values():
        for fw in entries:
            assert len(fw.get("evidence") or []) <= 10
