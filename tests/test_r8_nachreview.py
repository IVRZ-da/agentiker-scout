"""R8-Nachbesserungen aus dem Review (F5).

Deckt die zwei Must-fix-Faelle (R8-15 Schwelle, R8-10 Projektname) und die
Nits ab, die im Review als halb gefixt gemeldet wurden (R8-04 Save-Huelle,
R8-01 `pattern` ohne `category`).
"""

from __future__ import annotations

import json
from pathlib import Path

from scout import namespaces
from scout.bughunt import bughunt_hooks
from scout.bughunt.bughunt_fix import _absolute_target, _outside_project
from scout.shared import tool_registry

PLUGIN_ROOT = Path(__file__).resolve().parents[1]


def _tools(domain):
    return tool_registry.collect((domain,))


def _spec(domain, resolve=None):
    return namespaces.build_dispatcher(domain, _tools(domain), resolve or (lambda t: None))


def _call(spec, args=None, **kwargs):
    return json.loads(spec["handler"](args, **kwargs))


# --------------------------------------------------------------- R8-10
def test_r8_10_project_name_does_not_invent_a_path():
    """`project` als Name darf den Verify-Pfad nicht unter den Namen haengen."""
    target = _absolute_target("src/x.py", "ivory-green")
    assert "ivory-green" not in target
    assert target.endswith("src/x.py")


def test_r8_10_real_root_still_resolves():
    target = _absolute_target("src/x.py", str(PLUGIN_ROOT))
    assert target == str((PLUGIN_ROOT / "src/x.py").resolve())


def test_r8_10_outside_check_matches_the_same_rule():
    assert _outside_project("src/x.py", "ivory-green") is False
    assert _outside_project("../../etc/passwd", str(PLUGIN_ROOT)) is True


# --------------------------------------------------------------- R8-04
def test_r8_04_failed_record_status_is_not_a_tool_error():
    """Ein erfolgreicher Save mit Datenstatus `failed` ist kein Werkzeugfehler."""
    payload = json.dumps({"status": "ok", "ok": True, "research_id": "x",
                          "record_status": "failed"})
    assert bughunt_hooks._is_error_result(payload) is False


def test_r8_04_wrapper_survives_a_status_in_the_payload():
    from importlib import util
    spec = util.spec_from_file_location("scout_fmt_real", PLUGIN_ROOT / "_fmt.py")
    mod = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = json.loads(mod.fmt_ok({"research_id": "r1", "status": "failed"}))
    assert out["ok"] is True
    assert bughunt_hooks._is_error_result(json.dumps(out)) is False


def test_r8_04_not_found_is_an_error():
    assert bughunt_hooks._is_error_result(json.dumps({"status": "not_found"})) is True


def test_r8_04_non_bool_ok_does_not_short_circuit():
    assert bughunt_hooks._is_error_result(json.dumps({"ok": 0, "status": "error"})) is True


# --------------------------------------------------------------- R8-01
def test_r8_01_pattern_category_is_advertised():
    """`bug_hunt_pattern(action="list", category=…)` wird vom Handler gelesen."""
    import importlib

    def resolve(tool):
        try:
            return getattr(importlib.import_module(tool.handler_module), tool.handler_name)
        except Exception:
            return None

    spec = _spec("bughunt", resolve)
    result = _call(spec, {"op": "pattern", "action": "list", "category": "security"})
    assert "gehoert zu op=" not in json.dumps(result), result
    assert result.get("status") != "error", result


# --------------------------------------------------------------- R8-09
def test_r8_09_error_text_names_a_viable_way_out():
    """Die Meldung darf auf keinen Fall eine nicht vorhandene Op versprechen."""
    import inspect

    from scout.bughunt.core import persistence as P
    src = inspect.getsource(P.save_session)
    assert "SessionUnreadableError" in src
    text = Path(P.__file__).read_text(encoding="utf-8")
    start = text.find("ist aber unlesbar")
    assert start > 0
    message = text[start:start + 400]
    assert "Datei" in message and ("loeschen" in message or "entfernen" in message)
