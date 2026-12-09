"""R8-Nachlauf P3 — Gruppe D-analysis (D-09 bis D-12).

Ein Test je Befund:
- D-09: analysis_deadcode — kinds filtert den Shared-Pattern-Scan.
- D-10: analysis_security — kinds filtert den Scan, Fehler-Dicts zaehlen nicht.
- D-11: persist in analysis_security/analysis_performance ist kein No-Op.
- D-12: analysis_graph parst report-Strings statt AttributeError zu werfen.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from scout.analysis.tools import arch_deadcode, graph_patterns, perf_sec


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "sample.py").write_text("import os\n\n\ndef f():\n    return os.sep\n")
    return tmp_path


# ---------------------------------------------------------------------------
# D-09
# ---------------------------------------------------------------------------

def test_d09_deadcode_shared_scan_respects_kinds(project: Path) -> None:
    shared = {"pattern_matches": [{"pattern_id": "p1"}], "patterns_scanned": 3}

    with (
        patch.object(arch_deadcode, "_call_tool_direct", return_value={}),
        patch.object(arch_deadcode, "_call_tool", return_value={}),
        patch.object(arch_deadcode, "_persist_analysis"),
        patch.object(arch_deadcode, "_try_create_plan_follow_plan"),
        patch.object(arch_deadcode, "_try_create_bughunt_finding"),
        patch(
            "scout.analysis.tools.base._run_shared_pattern_scans",
            return_value=shared,
        ) as scan,
    ):
        imports_only = json.loads(
            arch_deadcode.analysis_deadcode_tool(
                {"path": str(project), "kinds": ["imports"]}
            )
        )
        quality = json.loads(
            arch_deadcode.analysis_deadcode_tool(
                {"path": str(project), "kinds": ["code-quality"]}
            )
        )

    assert "shared_patterns" not in imports_only["findings"]
    assert "shared_patterns_count" not in imports_only["summary"]
    assert scan.call_count == 1, "Shared-Scan darf nur bei code-quality laufen"

    assert quality["findings"]["shared_patterns"] == shared["pattern_matches"]
    assert quality["summary"]["shared_patterns_count"] == 1


# ---------------------------------------------------------------------------
# D-10
# ---------------------------------------------------------------------------

def test_d10_security_kinds_and_error_dicts_are_not_findings(project: Path) -> None:
    shared = {"pattern_matches": [{"pattern_id": "sec1"}], "patterns_scanned": 5}
    error_payload = {"error": "Unknown tool: code_search_by_error"}

    with (
        patch.object(perf_sec, "_call_tool", return_value={}),
        patch.object(perf_sec, "_persist_analysis", create=True),
        patch(
            "scout.shared.registry.registry.dispatch",
            return_value=error_payload,
        ),
        patch(
            "scout.analysis.tools.base._run_shared_pattern_scans",
            return_value=shared,
        ) as scan,
    ):
        errors_only = json.loads(
            perf_sec.analysis_security_tool(
                {"path": str(project), "kinds": ["errors"]}
            )
        )
        errors_only_scan_calls = scan.call_count

        vulnerable = json.loads(
            perf_sec.analysis_security_tool(
                {"path": str(project), "kinds": ["vulnerabilities"]}
            )
        )

    # kinds-Filter: kein Shared-Scan bei kinds=["errors"]
    assert errors_only_scan_calls == 0
    assert "shared_patterns" not in errors_only["findings"]

    # Fehler-Dict ist kein Fund, sondern wird separat ausgewiesen.
    # R16-23: der eine echte shared_patterns-Treffer zaehlt jetzt mit; vorher
    # meldete die Summary 0, obwohl die Sektion einen Fund hatte.
    assert vulnerable["summary"]["vulnerabilities_found"] == 1
    assert "security_patterns" not in vulnerable["findings"]
    assert any(
        "Unknown tool" in json.dumps(item) for item in vulnerable.get("errors", [])
    ), vulnerable

    # Ein echter Fund zaehlt weiterhin
    with (
        patch.object(perf_sec, "_call_tool", return_value={}),
        patch.object(perf_sec, "_persist_analysis", create=True),
        patch(
            "scout.shared.registry.registry.dispatch",
            return_value={"findings": [{"rule": "x"}]},
        ),
        # R16-23: der Shared-Scan zaehlt jetzt mit — hier isolieren, sonst
        # haengt die Zahl am echten Pattern-Store der Maschine.
        patch(
            "scout.analysis.tools.base._run_shared_pattern_scans",
            return_value={},
        ),
    ):
        real = json.loads(
            perf_sec.analysis_security_tool(
                {"path": str(project), "kinds": ["vulnerabilities"]}
            )
        )

    assert real["summary"]["vulnerabilities_found"] == 1
    assert real["findings"]["security_patterns"] == [{"rule": "x"}]


# ---------------------------------------------------------------------------
# D-11
# ---------------------------------------------------------------------------

def test_d11_persist_writes_analysis_memory(project: Path) -> None:
    calls: list[tuple[str, dict]] = []

    def _record(intent: str, report: dict, metadata: dict) -> None:
        calls.append((intent, metadata))

    with (
        patch.object(perf_sec, "_call_tool", return_value={}),
        patch.object(perf_sec, "_parallel_dispatch", return_value={}),
        patch.object(perf_sec, "_persist_analysis", _record, create=True),
        patch("scout.shared.registry.registry.dispatch", return_value=None),
    ):
        perf_sec.analysis_performance_tool(
            {"path": str(project), "persist": True}
        )
        perf_sec.analysis_security_tool(
            {"path": str(project), "kinds": ["errors"], "persist": True}
        )
        perf_sec.analysis_security_tool(
            {"path": str(project), "kinds": ["errors"], "persist": False}
        )

    intents = [intent for intent, _ in calls]
    assert intents == ["performance", "security"], calls
    assert all(meta.get("path") for _, meta in calls)


# ---------------------------------------------------------------------------
# D-12
# ---------------------------------------------------------------------------

def test_d12_graph_accepts_json_string_report() -> None:
    report = {"tool": "analysis_arch", "summary": {"cycles": 0, "layers": 2}}

    ok = json.loads(
        graph_patterns.analysis_graph_tool(
            {"report": json.dumps(report), "type": "summary"}
        )
    )
    assert ok["status"] == "ok"
    assert ok["report_tool"] == "analysis_arch"
    assert "cycles" in ok["graph"]

    # Liste von Reports (JSON-String) wird ebenfalls akzeptiert
    listed = json.loads(
        graph_patterns.analysis_graph_tool(
            {"report": json.dumps([{"tool": "first"}, report]), "type": "summary"}
        )
    )
    assert listed["status"] == "ok"
    assert listed["report_tool"] == "analysis_arch"

    # Unparsebarer String: klare Fehlerantwort statt Traceback
    bad = json.loads(
        graph_patterns.analysis_graph_tool({"report": "kein json", "type": "summary"})
    )
    assert bad["status"] == "error"
    message = bad.get("message") or bad.get("error") or ""
    assert "report" in message.lower()

# --------------------------------------------------------------- D-12 (diff)
def test_d12_analysis_diff_accepts_json_string_reports():
    """analysis_diff starb an `str.get()` — der Handler von D-12 war nicht dabei."""
    from scout.analysis.tools.diff_trend_watch import analysis_diff_tool

    a = json.dumps({"tool": "deadcode", "summary": {"orphans": 3}})
    b = json.dumps({"tool": "deadcode", "summary": {"orphans": 5}})
    out = json.loads(analysis_diff_tool({"report_a": a, "report_b": b}))
    assert out["status"] == "ok", out
    assert any(c["key"].endswith("orphans") for c in out["changes"]), out["changes"]


def test_d12_analysis_diff_rejects_broken_json_with_a_message():
    from scout.analysis.tools.diff_trend_watch import analysis_diff_tool

    out = json.loads(analysis_diff_tool({"report_a": "{kaputt", "report_b": "{}"}))
    assert out["status"] == "error"
    assert "JSON" in out.get("error", "") or "JSON" in out.get("message", "")
