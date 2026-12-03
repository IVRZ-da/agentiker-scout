"""R7-03/R7-04: Der Dispatcher haelt sich an das Schema, das er ausliefert.

Pruefebene: der echte Dispatcher (Schema + Handler) je Domain, nicht die
Domain-Handler. R7-03: 1460 von 1648 beworbenen (op,param)-Paaren wurden
abgewiesen. R7-04: 41 Ops waren in kwargs-Form unerreichbar.
"""

import json

import pytest

from scout import namespaces
from scout.shared import tool_registry


def _tools(domain):
    return tool_registry.collect((domain,))


def _spec(domain, resolve=None):
    return namespaces.build_dispatcher(domain, _tools(domain), resolve or (lambda t: None))


def _call(spec, args=None, **kwargs):
    return json.loads(spec["handler"](args, **kwargs))


class TestAdvertisedParametersAreAccepted:
    """R7-03: beworben heisst benutzbar."""

    def test_no_advertised_parameter_is_rejected_as_unknown(self):
        rejected = []
        total = 0
        for domain in namespaces.GROUPS:
            tools = _tools(domain)
            spec = namespaces.build_dispatcher(domain, tools, lambda t: None)
            merged = spec["schema"]["parameters"]["properties"]
            for tool in tools:
                short = namespaces._local_short(tool.name, domain)
                # Pflichtfelder mitliefern, damit nicht deren Fehler die
                # Unbekannt-Pruefung verdeckt.
                required = ((tool.schema or {}).get("parameters") or {}).get("required") or []
                base = {"op": short}
                for name in required:
                    if name != "op":
                        base[name] = "x"
                for prop in merged:
                    if prop == "op":
                        continue
                    total += 1
                    args = dict(base)
                    args.setdefault(prop, "x")
                    result = _call(spec, args)
                    if "Unbekannte Parameter" in str(result.get("error", "")):
                        rejected.append((domain, short, prop))
        assert total >= 1000
        assert rejected == [], f"{len(rejected)} von {total} beworbenen Paaren abgewiesen: {rejected[:5]}"

    def test_typo_is_still_rejected(self):
        spec = _spec("bughunt")
        result = _call(spec, {"op": "list", "session_id": "x", "severty": "P0"})
        assert result["status"] == "error"
        assert "Unbekannte Parameter" in result["error"]

    def test_enum_of_target_op_still_enforced(self):
        """R5-11 bleibt: der Wert wird gegen das Ziel-Op-Schema geprueft."""
        spec = _spec("bughunt")
        result = _call(spec, {"op": "list", "session_id": "x", "status": "gibtsnicht"})
        assert result["status"] == "error"
        assert "Wertfehler" in result["error"]


class TestKwargsCall:
    """R7-04: Hermes ruft den Handler je nach Pfad mit args-dict ODER kwargs."""

    def test_required_parameter_from_kwargs_reaches_handler(self):
        """R7-04 bleibt, R8-02 praezisiert: kwargs tragen alle AGENT-Parameter.

        Die Session-ID ist seit R8-02 immer Host-Injektion — sie kommt vom
        Dispatcher, nicht aus kwargs. Ein Agent, der eine fremde Hunt-Session
        adressieren will, setzt sie ins args-dict (dort gilt sie).
        """
        tools = _tools("bughunt")

        def resolve(tool):
            return lambda args, **kw: json.dumps({"seen": args})

        spec = namespaces.build_dispatcher("bughunt", tools, resolve)
        result = _call(spec, {"session_id": "proj-1"}, op="scan")
        assert "Pflichtparameter fehlt" not in str(result.get("error", "")), result
        assert result["seen"]["session_id"] == "proj-1"

    def test_every_required_parameter_is_reachable_in_kwargs_form(self):
        broken = []
        for domain in namespaces.GROUPS:
            tools = _tools(domain)

            def resolve(tool):
                return lambda args, **kw: json.dumps({"seen": args})

            spec = namespaces.build_dispatcher(domain, tools, resolve)
            for tool in tools:
                required = ((tool.schema or {}).get("parameters") or {}).get("required") or []
                short = namespaces._local_short(tool.name, domain)
                # R8-02: Host-Parameter (session_id) kommen nicht aus kwargs,
                # sondern aus dem args-dict — sonst waere die Matrix ein Test
                # gegen die Host-Injektion statt gegen die Erreichbarkeit.
                kwargs = {n: "x" for n in required
                          if n != "op" and not namespaces._is_host_kwarg(n, "x")}
                host = {n: "x" for n in required if namespaces._is_host_kwarg(n, "x")}
                result = _call(spec, host or None, op=short, **kwargs)
                if "Pflichtparameter fehlt" in str(result.get("error", "")):
                    broken.append(tool.name)
        assert broken == [], f"{len(broken)} Ops in kwargs-Form unerreichbar: {broken[:5]}"

    def test_host_session_id_is_not_taken_over(self):
        """B5 bleibt: die Hermes-Session-ID (local-<sha>) ist kein Projekt-Handle."""
        tools = _tools("bughunt")
        spec = namespaces.build_dispatcher("bughunt", tools, lambda t: None)
        result = _call(spec, None, op="scan", session_id="local-abc123def")
        assert "Pflichtparameter fehlt: session_id" in str(result.get("error", "")), result

    def test_host_kwargs_do_not_leak_into_args(self):
        tools = _tools("bughunt")

        def resolve(tool):
            return lambda args, **kw: json.dumps({"seen": sorted(args)})

        spec = namespaces.build_dispatcher("bughunt", tools, resolve)
        result = _call(spec, {"op": "list", "session_id": "x"}, parent_agent=object(),
                       tool_name="bughunt", run_id="r-1")
        assert result["seen"] == ["session_id"]


class TestOpEnumContract:
    """R7-18: Enum und Beschreibung muessen dasselbe versprechen."""

    @pytest.mark.parametrize("domain", namespaces.GROUPS)
    def test_enum_matches_description_promise(self, domain):
        spec = _spec(domain)
        op = spec["schema"]["parameters"]["properties"]["op"]
        assert "vollen Namen" not in op.get("description", "")
        assert set(op["enum"]) == {
            namespaces._local_short(t.name, domain) for t in _tools(domain)
        }
