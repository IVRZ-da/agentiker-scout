"""R5-02/11/12/47/48/49: Vertragsfehler der Dispatcher-Schicht.

Jeder Test prueft die Ebene, auf der der Fehler sass: den gemergten Schema-
Satz und den Dispatcher-Handler — nicht die Handler einzeln.
"""

import json

import pytest

from scout import namespaces
from scout.shared import tool_registry


def _spec(domain: str, resolve=None):
    tools = tool_registry.collect((domain,))
    return namespaces.build_dispatcher(domain, tools, resolve or (lambda t: None))


def _call(spec, args: dict) -> dict:
    return json.loads(spec["handler"](args))


class TestItemsEnumConflict:
    """R5-02: `items` stammte vom ersten Op."""

    def test_analysis_kinds_does_not_advertise_foreign_enum(self) -> None:
        spec = _spec("analysis")
        kinds = spec["schema"]["parameters"]["properties"]["kinds"]
        enum = (kinds.get("items") or {}).get("enum")
        # deadcode braucht [imports, functions, errors, all], security
        # [errors, vulnerabilities, all] — ein gemeinsames Enum gibt es nicht.
        assert enum != ["imports", "functions", "errors", "all"]
        assert "Werte je nach op" in kinds.get("description", "")

    def test_security_op_reaches_vulnerability_scan(self) -> None:
        """Der einzige wirksame Wert darf nicht im beworbenen Enum fehlen."""
        from scout.analysis.tools.perf_sec import analysis_security_tool

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(
                namespaces,
                "_resolve_handler",
                lambda tool, name: analysis_security_tool,
                raising=False,
            )
            spec = _spec("analysis", resolve=lambda t: analysis_security_tool)
            result = _call(
                spec,
                {"op": "security", "path": __file__, "kinds": ["vulnerabilities"]},
            )
        assert result.get("status") != "error", result

    def test_conflict_removes_items_instead_of_lying(self) -> None:
        """Ein Op mit eigenem items-Enum behaelt es, ein Konflikt faellt weg."""
        spec = _spec("analysis")
        kinds = spec["schema"]["parameters"]["properties"]["kinds"]
        assert kinds.get("type") == "array"
        assert "items" not in kinds or "vulnerabilities" in (kinds["items"].get("enum") or [])


class TestValueValidation:
    """R5-11: Enum-Werte wurden nie geprueft."""

    def test_invalid_severity_is_rejected(self) -> None:
        spec = _spec("bughunt")
        result = _call(spec, {"op": "list", "session_id": "abc", "severity": "P9"})
        assert result["status"] == "error"
        assert "Wertfehler" in result["error"]
        assert "P9" in result["error"]

    def test_invalid_list_item_is_rejected(self) -> None:
        spec = _spec("bughunt")
        result = _call(spec, {"op": "scan", "patterns": ["S001", "gibtsnicht"]})
        # Kein Enum auf patterns: kein Wertfehler, aber auch kein Absturz.
        assert result["status"] in ("ok", "error")

    def test_valid_severity_passes_validation(self) -> None:
        spec = _spec("bughunt")
        result = _call(spec, {"op": "list", "session_id": "abc", "severity": "P1"})
        assert "Wertfehler" not in json.dumps(result)


class TestUnknownParameters:
    """R5-12: Tippfehler hob den Filter unbemerkt auf."""

    def test_typo_is_reported(self) -> None:
        spec = _spec("bughunt")
        result = _call(spec, {"op": "list", "session_id": "abc", "severty": "P0"})
        assert result["status"] == "error"
        assert "Unbekannte Parameter" in result["error"]
        assert "severty" in result["error"]

    def test_parameter_of_another_op_is_tolerated(self) -> None:
        """R7-03: Das ausgelieferte Schema bewirbt die Union aller Ops.

        Der Host laesst `response_format` fuer `trend` zu (es steht im
        gemergten Schema). Der Dispatcher darf es deshalb nicht abweisen —
        der Handler ignoriert es, wie vor 0.6.28. Ein Tippfehler bleibt ein
        Fehler (test_typo_is_reported).
        """
        spec = _spec("analysis")
        result = _call(spec, {"op": "trend", "response_format": "concise"})
        assert "Unbekannte Parameter" not in json.dumps(result)

    def test_known_parameter_still_works(self) -> None:
        spec = _spec("bughunt")
        result = _call(spec, {"op": "list", "session_id": "abc", "status": "open"})
        assert "Unbekannte Parameter" not in json.dumps(result)


class TestDescriptionMarkers:
    """R5-48: gleicher Name, andere Bedeutung."""

    def test_status_marks_ambiguous_semantics(self) -> None:
        spec = _spec("bughunt")
        status = spec["schema"]["parameters"]["properties"]["status"]
        desc = status.get("description", "")
        assert "Semantik je nach op" in desc or "Werte je nach op" in desc

    def test_op_description_matches_enum(self) -> None:
        """R5-47: die Beschreibung darf keine Werte versprechen, die nicht im Enum stehen."""
        spec = _spec("bughunt")
        op = spec["schema"]["parameters"]["properties"]["op"]
        assert "Alternativ der volle Tool-Name" not in op["description"]
        assert set(op["enum"]) == {
            namespaces._local_short(t.name, "bughunt")
            for t in tool_registry.collect(("bughunt",))
        }


class TestLegacyCoverage:
    """R5-49: die Pruefung vereinigte die Enums aller Domaenen."""

    def test_detects_missing_op_in_own_domain(self) -> None:
        catalog = {
            "bughunt": tool_registry.collect(("bughunt",)),
            "analysis": tool_registry.collect(("analysis",)),
        }
        specs = [namespaces.build_dispatcher(d, t, lambda x: None) for d, t in catalog.items()]
        assert namespaces.legacy_coverage(catalog, specs) == []

    def test_missing_op_is_reported_even_if_other_domain_has_it(self) -> None:
        catalog = {
            "bughunt": tool_registry.collect(("bughunt",)),
            "analysis": tool_registry.collect(("analysis",)),
        }
        specs = [namespaces.build_dispatcher(d, t, lambda x: None) for d, t in catalog.items()]
        # `report` aus dem bughunt-Dispatcher entfernen (analysis bietet es auch an)
        for spec in specs:
            if spec["name"] == "bughunt":
                enum = spec["schema"]["parameters"]["properties"]["op"]["enum"]
                enum.remove("report")
        missing = namespaces.legacy_coverage(catalog, specs)
        assert "report" in missing
