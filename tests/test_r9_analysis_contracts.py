"""Runde 9, Welle 3 — Analyse-Vertraege (R9-05 bis R9-12).

* R9-05 — ``analysis_trend`` bewarb 4 Intents, der Handler schrieb 10 → die
  eigene Historie war ueber den gefilterten Op nicht abfragbar.
* R9-06 — ``_diff_dicts`` rief ``.keys()`` auf ``findings`` (eine Liste).
* R9-07 — der Dispatcher wies JSON-String-Reports ab, bevor der Handler sie
  parsen konnte (R8-D-12 war damit unerreichbar).
* R9-08 — ``analysis_graph`` kannte keine der realen code_intel-Formen.
* R9-09 — die Analysis→BugHunt-Bruecke erzeugte nie ein Finding
  (``severity="high"``, keine ``session_id``, leere Felder, Fehler verworfen).
* R9-10 — ``research_update(append)`` umging die Sources-Normalisierung.
* R9-11 — ``_parallel_dispatch`` maskierte Totalausfall als ``ok``.
* R9-12 — die Framework-Erkennung fand ``from fastapi import`` in Test-Strings.
"""
from __future__ import annotations

import importlib
import json
from unittest.mock import patch

import pytest

from scout import namespaces
from scout.shared import tool_registry


def _resolve(tool):
    if getattr(tool, "handler", None):
        return tool.handler
    return getattr(importlib.import_module(tool.handler_module), tool.handler_name)


def _spec(domain: str = "analysis") -> dict:
    return namespaces.build_dispatcher(domain, tool_registry.collect((domain,)), _resolve)


def _call(spec: dict, args: dict) -> dict:
    return json.loads(spec["handler"](args))


def _tool_handler(domain: str, name: str):
    for entry in tool_registry.collect((domain,)):
        if entry.name == name:
            module = importlib.import_module(entry.handler_module)
            return getattr(module, entry.handler_name)
    raise AssertionError(f"{name} nicht registriert")


# ── R9-05 ────────────────────────────────────────────────────────────


class TestTrendIntentEnum:
    def test_schema_enum_matches_code(self):
        from scout.analysis.tools.intents import TREND_INTENTS

        enum = _spec()["schema"]["parameters"]["properties"]["intent"]["enum"]
        assert set(enum) == set(TREND_INTENTS)
        assert {"db", "performance", "security", "bug", "web"} <= set(enum)

    @pytest.mark.parametrize("intent", ["db", "performance", "security", "bug", "web"])
    def test_self_written_intents_are_accepted(self, intent):
        result = _call(_spec(), {"op": "trend", "intent": intent, "days": 7})
        assert "Wertfehler" not in str(result.get("error", ""))
        assert result.get("status") != "error", result


# ── R9-06 ────────────────────────────────────────────────────────────


class TestDiffListReports:
    def test_report_findings_are_lists(self):
        handler = _tool_handler("analysis", "analysis_diff")
        report_a = {"tool": "analysis_report", "findings": [
            {"id": "f1", "severity": "P3"},
        ]}
        report_b = {"tool": "analysis_report", "findings": [
            {"id": "f1", "severity": "P2"},
            {"id": "f2", "severity": "P3"},
        ]}
        result = json.loads(handler({"report_a": report_a, "report_b": report_b}))
        assert result.get("status") == "ok", result
        text = json.dumps(result, ensure_ascii=False)
        assert "f2" in text          # neuer Befund erkannt
        assert "P2" in text          # Verschaerfung erkannt

    def test_identical_lists_produce_no_changes(self):
        handler = _tool_handler("analysis", "analysis_diff")
        report = {"tool": "analysis_report", "findings": [{"id": "f1", "severity": "P3"}]}
        result = json.loads(handler({"report_a": report, "report_b": report}))
        assert result.get("status") == "ok", result
        # Der Top-Level-Vergleich meldet unveraenderte Skalare als "unchanged"
        # (Altverhalten) — entscheidend ist, dass die Liste nicht als geaendert
        # gilt.
        assert not [c for c in result.get("changes", [])
                    if str(c.get("key", "")).startswith("findings")]


# ── R9-07 ────────────────────────────────────────────────────────────


class TestReportStringAccepted:
    def test_json_string_reports_reach_the_handler(self):
        spec = _spec()
        report_a = json.dumps({"tool": "analysis_inspect", "summary": {"errors": 1}})
        report_b = json.dumps({"tool": "analysis_inspect", "summary": {"errors": 3}})
        result = _call(spec, {"op": "diff", "report_a": report_a, "report_b": report_b})
        assert result.get("status") != "error", result
        assert "Typfehler" not in str(result.get("error", ""))

    def test_wrong_type_is_still_rejected(self):
        spec = _spec()
        result = _call(spec, {"op": "diff", "report_a": 42, "report_b": "{}"})
        assert result.get("status") == "error"
        assert "Typfehler" in result.get("error", "")

    def test_graph_report_accepts_string(self):
        spec = _spec()
        report = json.dumps({"tool": "code_dependency_graph",
                             "edges": [{"from": "a", "to": "b"}]})
        result = _call(spec, {"op": "graph", "report": report, "type": "dependency"})
        assert result.get("status") != "error", result
        assert "no_data" not in str(result.get("graph", ""))


# ── R9-08 ────────────────────────────────────────────────────────────


class TestGraphForms:
    def _graph(self, report: dict, graph_type: str) -> str:
        handler = _tool_handler("analysis", "analysis_graph")
        result = json.loads(handler({"report": report, "type": graph_type}))
        return result.get("graph", "")

    def test_edges_dict_renders_real_nodes(self):
        graph = self._graph(
            {"tool": "code_dependency_graph",
             "edges": [{"from": "src/a.py", "to": "src/b.py"}]},
            "dependency",
        )
        assert "no_data" not in graph
        assert "-->" in graph
        assert "src_a_py" in graph       # Knoten-ID bereinigt
        assert "src/a.py" in graph       # Original als Label

    def test_mermaid_is_passed_through(self):
        graph = self._graph({"mermaid": "flowchart LR\n  a --> b"}, "dependency")
        assert graph.startswith("```mermaid")
        assert "flowchart LR" in graph
        assert "a_-" not in graph

    def test_cycles_dict_form(self):
        graph = self._graph(
            {"tool": "code_cycle_detector",
             "cycles": [{"cycle": ["pkg/a.py", "pkg/b.py"], "length": 2}]},
            "cycles",
        )
        assert "no_cycles" not in graph
        assert "-->" in graph
        assert "pkg_a_py" in graph


# ── R9-09 ────────────────────────────────────────────────────────────


class TestAnalysisToBugHunt:
    def test_severity_mapping(self):
        from scout.analysis.tools.base import _to_bughunt_severity

        assert _to_bughunt_severity("high") == "P1"
        assert _to_bughunt_severity("medium") == "P2"
        assert _to_bughunt_severity("critical") == "P0"
        assert _to_bughunt_severity("P3") == "P3"
        assert _to_bughunt_severity("voellig-anderes") == "P2"

    def test_finding_lands_in_the_open_session(self, tmp_path):
        from scout.analysis.tools import base as analysis_base
        from scout.bughunt.core import persistence
        from scout.bughunt.core.model import BugHuntSession
        from scout.shared.registry import registry

        project = tmp_path / "proj"
        project.mkdir()
        sessions_dir = tmp_path / "sessions"
        sessions_dir.mkdir()
        session = BugHuntSession(project=str(project))

        class _Entry:
            handler = staticmethod(_tool_handler("bughunt", "bug_hunt_finding"))

        with patch.object(persistence, "SESSIONS_DIR", sessions_dir), \
                patch.object(registry, "get_entry",
                             lambda name: _Entry() if name == "bug_hunt_finding" else None):
            persistence.save_session(session)
            result = analysis_base._try_create_bughunt_finding(
                "high", "Architektur-Zyklen: 2", {
                    "tool": "analysis_architecture",
                    "path": str(project),
                    "cycles": 2,
                })
            assert result["ok"] is True, result
            stored = persistence.load_session(session.session_id)
            assert stored is not None
            assert len(stored.findings) == 1
            finding = stored.findings[0]
            assert finding["severity"] == "P1"
            assert finding["file"] == str(project)
            assert finding["description"]

    def test_without_session_the_reason_is_returned(self, tmp_path):
        from scout.analysis.tools import base as analysis_base
        from scout.bughunt.core import persistence
        from scout.shared.registry import registry

        sessions_dir = tmp_path / "sessions"
        sessions_dir.mkdir()
        project = tmp_path / "proj"
        project.mkdir()

        class _Entry:
            handler = staticmethod(_tool_handler("bughunt", "bug_hunt_finding"))

        with patch.object(persistence, "SESSIONS_DIR", sessions_dir), \
                patch.object(registry, "get_entry",
                             lambda name: _Entry() if name == "bug_hunt_finding" else None):
            result = analysis_base._try_create_bughunt_finding(
                "medium", "Dead Code: 3", {"tool": "analysis_deadcode", "path": str(project)})
        assert result["ok"] is False
        assert "Session" in result["message"]

    def test_rejection_is_not_swallowed(self, tmp_path):
        """Eine Ablehnung des Ziel-Tools darf nicht als Erfolg gelten."""
        from scout.analysis.tools import base as analysis_base
        from scout.bughunt.core import persistence
        from scout.bughunt.core.model import BugHuntSession
        from scout.shared.registry import registry

        project = tmp_path / "proj"
        project.mkdir()
        sessions_dir = tmp_path / "sessions"
        sessions_dir.mkdir()
        session = BugHuntSession(project=str(project))

        class _Entry:
            handler = staticmethod(lambda args: json.dumps(
                {"status": "error", "error": "Titel fehlt"}))

        with patch.object(persistence, "SESSIONS_DIR", sessions_dir), \
                patch.object(registry, "get_entry",
                             lambda name: _Entry() if name == "bug_hunt_finding" else None):
            persistence.save_session(session)
            result = analysis_base._try_create_bughunt_finding(
                "high", "x", {"path": str(project)})
        assert result["ok"] is False
        assert "Titel" in result["message"]


# ── R9-10 ────────────────────────────────────────────────────────────


class TestResearchAppend:
    def test_sources_string_is_not_split_into_characters(self):
        from scout.research.tools import crud

        data = {"findings": []}
        crud._append_findings(
            data, {"append_findings": [{"finding": "x", "sources": "https://b.example"}]})
        assert data["findings"][0]["sources"] == ["https://b.example"]

    def test_textual_relevance_does_not_abort(self):
        from scout.research.tools import crud

        data = {"sources": []}
        crud._append_sources(
            data, {"append_sources": [{"url": "u", "title": "t", "relevance": "hoch"}]})
        assert data["sources"][0]["relevance"] == 0.5

    def test_numeric_relevance_is_kept(self):
        from scout.research.tools import crud

        data = {"sources": []}
        crud._append_sources(
            data, {"append_sources": [{"url": "u", "title": "t", "relevance": "0.8"}]})
        assert data["sources"][0]["relevance"] == pytest.approx(0.8)


# ── R9-11 ────────────────────────────────────────────────────────────


class TestParallelDispatch:
    def test_text_result_is_an_error_not_a_section(self, monkeypatch):
        from scout.analysis.tools import base

        monkeypatch.setattr(base, "_call_tool", lambda name, timeout=0, **kw: "Panel-Text")
        result = base._parallel_dispatch(
            [{"key": "a", "name": "code_a", "kwargs": {}},
             {"key": "b", "name": "code_b", "kwargs": {}}], timeout=5)
        assert "a" not in result and "b" not in result
        assert "a_error" in result and "b_error" in result
        assert "dispatch_error" in result

    def test_partial_failure_keeps_the_good_section(self, monkeypatch):
        from scout.analysis.tools import base

        def fake(name, timeout=0, **kwargs):
            if name == "code_b":
                return {"error": "boom"}
            return {"tool": name}

        monkeypatch.setattr(base, "_call_tool", fake)
        result = base._parallel_dispatch(
            [{"key": "a", "name": "code_a", "kwargs": {}},
             {"key": "b", "name": "code_b", "kwargs": {}}], timeout=5)
        assert result["a"] == {"tool": "code_a"}
        assert "b" not in result
        assert result["b_error"] == "boom"
        assert "dispatch_error" not in result

    def test_kwargs_are_forwarded(self, monkeypatch):
        from scout.analysis.tools import base

        seen: dict = {}

        def fake(name, timeout=0, **kwargs):
            seen[name] = kwargs
            return {}

        monkeypatch.setattr(base, "_call_tool", fake)
        base._parallel_dispatch(
            [{"key": "a", "name": "code_graph", "kwargs": {"path": "/x", "depth": 2}}],
            timeout=5)
        assert seen["code_graph"] == {"path": "/x", "depth": 2}


# ── R9-12 ────────────────────────────────────────────────────────────


class TestFrameworkDetector:
    def _frameworks(self, root) -> dict:
        from scout.shared.detectors.public import detect_frameworks

        return detect_frameworks(str(root))["frameworks"]

    def test_test_string_does_not_make_it_a_fastapi_project(self, tmp_path):
        tests = tmp_path / "tests"
        tests.mkdir()
        (tests / "test_x.py").write_text(
            "example = 'from fastapi import FastAPI'\n", encoding="utf-8")
        backend = self._frameworks(tmp_path).get("backend", [])
        assert [fw["name"] for fw in backend] == []

    def test_real_import_is_detected(self, tmp_path):
        (tmp_path / "app.py").write_text("from fastapi import FastAPI\n", encoding="utf-8")
        backend = self._frameworks(tmp_path).get("backend", [])
        assert "fastapi" in [fw["name"] for fw in backend]

    def test_indented_import_is_detected(self, tmp_path):
        (tmp_path / "app.py").write_text(
            "def build():\n    from fastapi import FastAPI\n    return FastAPI()\n",
            encoding="utf-8")
        backend = self._frameworks(tmp_path).get("backend", [])
        assert "fastapi" in [fw["name"] for fw in backend]

    def test_own_detector_table_does_not_self_match(self, tmp_path):
        detectors = tmp_path / "shared" / "detectors"
        detectors.mkdir(parents=True)
        (detectors / "catalog.py").write_text(
            'MARKERS = [("**/*.py", "from fastapi import", "high")]\n', encoding="utf-8")
        backend = self._frameworks(tmp_path).get("backend", [])
        # Die eigene Datei ist kein Fixture-Pfad, aber der Marker steht als
        # Literal mitten in der Zeile — kein Zeilenanfang, also kein Treffer.
        assert "fastapi" not in [fw["name"] for fw in backend]
