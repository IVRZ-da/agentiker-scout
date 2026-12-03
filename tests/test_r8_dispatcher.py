"""R8 A-01/A-02/A-03/A-04+B-08: Dispatcher-Annahme, Host-kwarg, Meldetext, Status.

Pruefebene: der echte Dispatcher aus :mod:`scout.namespaces` je Domain (Schema +
Handler), dazu die echten Formatter/Fehlerklassifikatoren der beruehrten Module.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from scout import namespaces
from scout.bughunt import bughunt_hooks
from scout.shared import tool_registry

PLUGIN_ROOT = Path(__file__).resolve().parents[1]


def _tools(domain):
    return tool_registry.collect((domain,))


def _spec(domain, resolve=None):
    return namespaces.build_dispatcher(domain, _tools(domain), resolve or (lambda t: None))


def _call(spec, args=None, **kwargs):
    return json.loads(spec["handler"](args, **kwargs))


def _owners(domain, prop):
    """Welche Ops einer Domain bewerben ``prop``? (aus den echten Schemas)"""
    owners = []
    for tool in _tools(domain):
        props = ((tool.schema or {}).get("parameters") or {}).get("properties") or {}
        if prop in props:
            owners.append(namespaces._local_short(tool.name, domain))
    return sorted(owners)


# ======================================================================
# A-01 — fremder Parameter wird abgewiesen statt still geschluckt
# ======================================================================

class TestForeignParameterIsRejected:
    """R7-03 pruefte nur gegen die Union: 1479 von 1668 fremden Paaren wurden
    angenommen und liefen in ein Feld, das der Ziel-Handler nie liest
    (`bug_hunt_finding(path=...)` speicherte `file=''` und meldete
    `created: true`)."""

    def test_r8_a01_foreign_parameter_names_its_owning_op(self):
        spec = _spec("bughunt")
        result = _call(
            spec,
            {"op": "finding", "session_id": "s1", "title": "T", "path": "/proj/a.py"},
        )
        assert result["status"] == "error", result
        message = result["error"]
        # `path` gehoert nicht zu `finding`, sondern zu `scan`/`history`.
        assert "'path' gehoert zu op=" in message, message
        for owner in _owners("bughunt", "path"):
            assert owner in message, (owner, message)

    def test_r8_a01_handler_is_never_reached_for_a_foreign_parameter(self):
        """Kein stiller Erfolg: das Ziel-Tool darf gar nicht erst laufen."""
        calls: list[dict] = []

        def resolve(tool):
            return lambda args, **kw: calls.append(dict(args)) or json.dumps({"status": "ok"})

        spec = namespaces.build_dispatcher("bughunt", _tools("bughunt"), resolve)
        result = _call(
            spec,
            {"op": "finding", "session_id": "s1", "title": "T", "path": "/proj/a.py"},
        )
        assert result["status"] == "error"
        assert calls == [], f"Handler lief trotz fremdem Parameter: {calls}"

    def test_r8_a01_own_parameter_still_reaches_the_handler(self):
        """Die Annahme wird nur verschaerft, nicht verschoben."""
        seen: list[dict] = []

        def resolve(tool):
            return lambda args, **kw: seen.append(dict(args)) or json.dumps({"status": "ok"})

        spec = namespaces.build_dispatcher("bughunt", _tools("bughunt"), resolve)
        result = _call(spec, {"op": "finding", "session_id": "s1", "title": "T",
                              "file": "a.py", "line": 3})
        assert result["status"] == "ok", result
        assert seen == [{"session_id": "s1", "title": "T", "file": "a.py", "line": 3}]

    def test_r8_a01_advertised_union_surface_is_unchanged(self):
        """Die beworbene Flaeche bleibt die Union — nur die Annahme ist pro Op."""
        spec = _spec("bughunt")
        merged = spec["schema"]["parameters"]["properties"]
        assert "path" in merged and "path" not in _owners("bughunt", "finding")
        assert set(merged["op"]["enum"]) == {
            namespaces._local_short(t.name, "bughunt") for t in _tools("bughunt")
        }

    def test_r8_a01_unknown_parameter_is_still_an_error(self):
        spec = _spec("bughunt")
        result = _call(spec, {"op": "list", "session_id": "x", "severty": "P0"})
        assert result["status"] == "error"
        assert "Unbekannte Parameter" in result["error"]

    def test_r8_a01_legacy_response_format_stays_accepted(self):
        """Framework-Parameter werden zentral ausgewertet, nicht pro Op beworben."""
        spec = _spec("bughunt")

        def resolve(tool):
            return lambda args, **kw: json.dumps({"status": "ok", "seen": sorted(args)})

        spec = namespaces.build_dispatcher("bughunt", _tools("bughunt"), resolve)
        result = _call(spec, {"op": "scan", "session_id": "s1", "response_format": "concise"})
        assert result["status"] == "ok", result


# ======================================================================
# A-02 — session_id aus kwargs ist immer Host-Injektion
# ======================================================================

class TestHostSessionId:
    """Der Host injiziert `session_id=<agent.session_id>` bei *jedem* Aufruf;
    die Praefix-Heuristik (`local-`) erkannte nur CLI-Sessions."""

    def test_r8_a02_subagent_session_id_is_not_taken_over(self):
        seen: list[dict] = []

        def resolve(tool):
            return lambda args, **kw: seen.append(dict(args)) or json.dumps({"status": "ok"})

        spec = namespaces.build_dispatcher("bughunt", _tools("bughunt"), resolve)
        result = _call(spec, None, op="history", session_id="20261203_232320_3a7726")
        assert result["status"] == "ok", result
        assert seen and "session_id" not in seen[0], seen

    def test_r8_a02_api_session_id_is_not_taken_over(self):
        seen: list[dict] = []

        def resolve(tool):
            return lambda args, **kw: seen.append(dict(args)) or json.dumps({"status": "ok"})

        spec = namespaces.build_dispatcher("bughunt", _tools("bughunt"), resolve)
        _call(spec, None, op="history", session_id="api_9f2c0c1e-77aa-4a1f-9c7e-1f2b3c4d5e6f")
        assert seen and "session_id" not in seen[0], seen

    def test_r8_a02_required_session_id_reports_a_missing_parameter(self):
        """`list` braucht eine Projekt-Session — die Host-ID erfuellt sie nicht."""
        spec = _spec("bughunt")
        result = _call(spec, None, op="list", session_id="20261203_232320_3a7726")
        assert result["status"] == "error", result
        assert "Pflichtparameter fehlt: session_id" in result["error"], result
        assert "nicht gefunden" not in result["error"], result

    def test_r8_a02_explicit_args_session_id_wins(self):
        seen: list[dict] = []

        def resolve(tool):
            return lambda args, **kw: seen.append(dict(args)) or json.dumps({"status": "ok"})

        spec = namespaces.build_dispatcher("bughunt", _tools("bughunt"), resolve)
        result = _call(spec, {"op": "list", "session_id": "proj-42"},
                       session_id="20261203_232320_3a7726")
        assert result["status"] == "ok", result
        assert seen == [{"session_id": "proj-42"}]

    def test_r8_a02_no_prefix_heuristic_left(self):
        assert namespaces._is_host_kwarg("session_id", "proj-42") is True
        assert namespaces._is_host_kwarg("session_id", "local-abc") is True


# ======================================================================
# A-03 — der Meldetext nennt die Pruefmenge, gegen die geprueft wird
# ======================================================================

class TestErrorTextMatchesCheckedSet:
    def test_r8_a03_unknown_parameter_lists_the_union(self):
        spec = _spec("bughunt")
        result = _call(spec, {"op": "list", "session_id": "x", "severty": "P0"})
        message = result["error"]
        assert "Erlaubt (op-uebergreifend)" in message, message
        merged = spec["schema"]["parameters"]["properties"]
        # Die Liste ist die tatsaechliche Pruefmenge, nicht nur der Ziel-Op.
        for prop in ("path", "title", "limit", "pattern"):
            assert prop in merged, prop
            assert prop in message, (prop, message)

    def test_r8_a03_target_op_list_names_only_that_op(self):
        """Bei einem op-fremden Parameter ist der Ziel-Op die richtige Auskunft."""
        spec = _spec("bughunt")
        result = _call(spec, {"op": "finding", "session_id": "s1", "title": "T",
                              "path": "/proj/a.py"})
        message = result["error"]
        assert "Erlaubt (op-uebergreifend)" not in message, message
        assert "Erlaubt:" in message, message


# ======================================================================
# A-04 / B-08 — Tool-Status und Datenstatus sind getrennt
# ======================================================================

def _real_fmt():
    """Die echte ``_fmt.py`` laden.

    ``tests/conftest.py`` ersetzt ``scout._fmt`` in ``sys.modules`` durch einen
    Mock (``{"status": "ok", **data}``) — genau der Fehler, den A-04 behebt.
    Deshalb hier direkt aus der Datei laden.
    """
    spec = importlib.util.spec_from_file_location("scout_r8_real_fmt", PLUGIN_ROOT / "_fmt.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def real_fmt():
    return _real_fmt()


class TestToolStatusVersusRecordStatus:
    def test_r8_a04_failed_record_is_an_error_but_keeps_its_data_status(self, real_fmt):
        payload = json.loads(real_fmt.fmt_research_status({"status": "failed", "research_id": "r1"}))
        # Rueckwaertskompatibilitaet: Leser des Datenstatus sehen weiter `failed`.
        assert payload["status"] == "failed"
        assert payload["record_status"] == "failed"
        assert payload["ok"] is False
        assert bughunt_hooks._is_error_result(json.dumps(payload)) is True

    def test_r8_a04_completed_record_is_a_success(self, real_fmt):
        payload = json.loads(real_fmt.fmt_research_status({"status": "completed"}))
        assert payload["status"] == "completed"
        assert payload["ok"] is True
        assert bughunt_hooks._is_error_result(json.dumps(payload)) is False

    def test_r8_a04_not_found_is_an_error(self, real_fmt):
        payload = json.loads(real_fmt.fmt_research_status({"status": "not_found"}))
        assert payload["ok"] is False
        assert bughunt_hooks._is_error_result(json.dumps(payload)) is True

    def test_r8_a04_default_status_stays_a_success(self, real_fmt):
        payload = json.loads(real_fmt.fmt_research_status({"research_id": "r1"}))
        assert payload["status"] == "ok"
        assert bughunt_hooks._is_error_result(json.dumps(payload)) is False

    def test_r8_a04_ok_field_wins_over_data_status(self):
        assert bughunt_hooks._is_error_result(
            json.dumps({"ok": True, "status": "failed"})) is False
        assert bughunt_hooks._is_error_result(
            json.dumps({"ok": False, "status": "completed"})) is True

    def test_r8_a04_legacy_payloads_without_ok_still_classify(self):
        assert bughunt_hooks._is_error_result(json.dumps({"status": "error"})) is True
        assert bughunt_hooks._is_error_result(json.dumps({"status": "failed"})) is True
        assert bughunt_hooks._is_error_result(json.dumps({"status": "not_found"})) is True
        assert bughunt_hooks._is_error_result(
            json.dumps({"status": "ok", "error": "partial failure"})) is False
        assert bughunt_hooks._is_error_result(json.dumps({"error": "kaputt"})) is True
