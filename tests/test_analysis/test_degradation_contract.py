"""R16-05: einheitlicher Degradationsvertrag fuer alle Analyse-Tools.

Vorher meldeten inspect, architecture, deadcode, diff_analysis und security
``status=ok``, auch wenn keine einzige Sektion geliefert hatte. Nur
performance und review hatten den Vertrag.
"""
from __future__ import annotations

import json
from unittest.mock import patch

from scout.analysis.tools import diff_trend_watch, perf_sec
from scout.analysis.tools import inspect as inspect_mod
from scout.analysis.tools.base import _degradation, _degradation_from_errors

MOD_INSPECT = "scout.analysis.tools.inspect._call_tool"


# ── Helper direkt ──────────────────────────────────────────────────────


def test_degradation_none_when_complete():
    result = {}
    assert _degradation(result, {"a": {"x": 1}, "b": {"y": 2}}, 2, "t") is None
    assert result["sections_completed"] == 2
    assert result["degraded"] is False


def test_degradation_partial():
    result = {}
    out = _degradation(result, {"a": {"x": 1}, "b_error": "boom"}, 2, "t")
    assert out is not None
    data = json.loads(out)
    assert data["status"] == "partial"
    assert data["ok"] is True
    assert data["degraded"] is True
    assert data["sections_completed"] == 1
    assert "1 von 2" in data["message"]


def test_degradation_total_failure():
    result = {}
    out = _degradation(result, {"a_error": "x", "b_error": "y"}, 2, "t")
    data = json.loads(out)
    assert data["status"] == "error"
    assert data["ok"] is False


def test_degradation_empty_dispatch_is_error():
    result = {}
    out = _degradation(result, {}, 0, "t")
    data = json.loads(out)
    assert data["status"] == "error"
    assert data["degraded"] is True


def test_degradation_from_errors():
    out = _degradation_from_errors(
        {}, {"duplicates_error": "x", "unused_imports": [1]}, "t")
    data = json.loads(out)
    assert data["status"] == "partial"
    assert data["failed_sections"] == ["duplicates_error"]

    out = _degradation_from_errors({}, {"duplicates_error": "x"}, "t")
    assert json.loads(out)["status"] == "error"
    assert _degradation_from_errors({}, {"duplicates": [1]}, "t") is None


# ── Tools, deren Sektionen komplett ausfallen ──────────────────────────


def _dead_call_tool(name, timeout=0, **kwargs):
    raise RuntimeError(f"{name}: kein Host-Ergebnis")


def test_inspect_total_failure_is_error(tmp_path):
    target = tmp_path / "mod.py"
    target.write_text("def foo():\n    return 1\n")
    with patch(MOD_INSPECT, side_effect=_dead_call_tool):
        data = json.loads(inspect_mod.analysis_inspect_tool(
            {"path": str(target), "depth": 1, "persist": False}))
    assert data["status"] == "error"
    assert data["degraded"] is True


def test_diff_analysis_total_failure_is_error(tmp_path):
    (tmp_path / "mod.py").write_text("x = 1\n")
    with patch("scout.analysis.tools.base._call_tool", side_effect=_dead_call_tool):
        data = json.loads(diff_trend_watch.analysis_diff_analysis_tool(
            {"path": str(tmp_path)}))
    assert data["status"] == "error"
    assert data["degraded"] is True


def test_security_total_failure_is_error(tmp_path):
    (tmp_path / "mod.py").write_text("x = 1\n")
    with (
        patch.object(perf_sec, "_call_tool", side_effect=_dead_call_tool),
        patch("scout.shared.registry.registry.dispatch", side_effect=RuntimeError("x")),
        patch("scout.analysis.tools.base._run_shared_pattern_scans",
              side_effect=RuntimeError("y")),
    ):
        data = json.loads(perf_sec.analysis_security_tool(
            {"path": str(tmp_path), "persist": False, "error": "ImportError"}))
    assert data["status"] == "error"
    assert data["degraded"] is True


def test_security_timeout_says_timeout_not_store(tmp_path):
    """R16-21: die Meldung nennt den echten Grund."""
    (tmp_path / "mod.py").write_text("x = 1\n")
    with (
        patch.object(perf_sec, "_call_tool", return_value={}),
        patch("scout.shared.registry.registry.dispatch", return_value=None),
        patch("scout.analysis.tools.base._run_shared_pattern_scans",
              return_value={"incomplete": True, "patterns_scanned": 3}),
    ):
        data = json.loads(perf_sec.analysis_security_tool(
            {"path": str(tmp_path), "persist": False}))
    assert data["status"] == "partial"
    assert "Store" not in data["message"]
    assert "Timeout" in data["message"]


def test_deadcode_section_failure_is_partial(tmp_path):
    """R16-05: ein ausgefallener Abschnitt ist kein sauberes "ok"."""
    from scout.analysis.tools import arch_deadcode

    (tmp_path / "mod.py").write_text("x = 1\n")
    with (
        patch.object(arch_deadcode, "_call_tool_direct",
                     side_effect=RuntimeError("unused down")),
        patch.object(arch_deadcode, "_call_tool",
                     side_effect=RuntimeError("duplicates down")),
        patch("scout.analysis.tools.base._run_shared_pattern_scans",
              side_effect=RuntimeError("scan down")),
    ):
        data = json.loads(arch_deadcode.analysis_deadcode_tool(
            {"path": str(tmp_path), "persist": False}))
    assert data["status"] in ("partial", "error")
    assert data["degraded"] is True
