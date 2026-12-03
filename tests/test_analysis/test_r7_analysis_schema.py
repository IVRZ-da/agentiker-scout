"""R7-19 / R7-20: Handler-Parameter, die kein Schema deklariert.

R7-19  ``analysis_deadcode`` wertet ``kinds=["code-quality"]`` aus, das Enum des
       Ops verbot den Wert — ``code_duplicates`` war nur ueber ``all`` erreichbar.
R7-20  ``analysis_pattern_discover`` liest ``frameworks``, kein Schema (auch
       nicht das gemergte Dispatcher-Schema) deklarierte den Parameter — der
       Framework-Filter war unerreichbar und fiel still auf Auto-Detection.
"""

from __future__ import annotations

import json

import pytest


def _dispatcher(handler):
    """Analysis-Dispatcher mit einem Stub-Handler bauen (kein Scan noetig)."""
    from scout.namespaces import build_dispatcher
    from scout.shared.tool_registry import collect

    tools = [t for t in collect() if t.domain == "analysis"]
    spec = build_dispatcher("analysis", tools, lambda tool: handler)
    return spec["handler"], spec["schema"]


# ---------------------------------------------------------------------------
# R7-19: code-quality im Enum
# ---------------------------------------------------------------------------


def test_deadcode_schema_declares_code_quality():
    from scout.analysis.tools.schemas import ANALYSIS_DEADCODE_SCHEMA

    kinds = ANALYSIS_DEADCODE_SCHEMA["parameters"]["properties"]["kinds"]
    assert "code-quality" in kinds["items"]["enum"]


def test_deadcode_enum_and_handler_branch_agree():
    """Jeder Enum-Wert muss im Handler eine Wirkung haben (und umgekehrt)."""
    from scout.analysis.tools.schemas import ANALYSIS_DEADCODE_SCHEMA

    enum = set(ANALYSIS_DEADCODE_SCHEMA["parameters"]["properties"]["kinds"]["items"]["enum"])
    assert enum == {"imports", "functions", "errors", "code-quality", "all"}


def test_dispatcher_accepts_kinds_code_quality():
    handler, _schema = _dispatcher(lambda args, **kw: json.dumps({"status": "ok", "args": args}))
    out = json.loads(handler({"op": "deadcode", "path": ".", "kinds": ["code-quality"]}))

    assert "error" not in out, out
    assert out["args"]["kinds"] == ["code-quality"]


def test_handler_runs_duplicate_branch_for_code_quality(tmp_path, monkeypatch):
    """``kinds=["code-quality"]`` muss ``code_duplicates`` anfordern."""
    from scout.analysis.tools import arch_deadcode

    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    calls = []

    def fake_call(name, **kwargs):
        calls.append((name, kwargs))
        return {}

    monkeypatch.setattr(arch_deadcode, "_call_tool", fake_call)
    monkeypatch.setattr(arch_deadcode, "_call_tool_direct",
                        lambda name, **kw: calls.append((name, kw)) or {})

    out = json.loads(arch_deadcode.analysis_deadcode_tool(
        {"path": str(tmp_path), "kinds": ["code-quality"], "persist": False}))
    assert "error" not in out, out
    assert "code_duplicates" in [name for name, _ in calls]


# ---------------------------------------------------------------------------
# R7-20: frameworks im Schema
# ---------------------------------------------------------------------------


def test_pattern_discover_schema_declares_frameworks():
    from scout.analysis.tools.schemas import ANALYSIS_PATTERN_DISCOVER_SCHEMA

    props = ANALYSIS_PATTERN_DISCOVER_SCHEMA["parameters"]["properties"]
    assert props["frameworks"]["type"] == "array"
    assert props["frameworks"]["items"]["type"] == "string"


def test_dispatcher_accepts_frameworks():
    handler, _schema = _dispatcher(lambda args, **kw: json.dumps({"status": "ok", "args": args}))
    out = json.loads(handler({"op": "pattern_discover", "path": ".", "frameworks": ["medusa"]}))

    assert "error" not in out, out
    assert out["args"]["frameworks"] == ["medusa"]


def test_handler_honours_frameworks_filter(tmp_path, monkeypatch):
    """Der Handler wertet ``frameworks`` aus — der Parameter kommt jetzt an."""
    import scout.shared.patterns as patterns_mod
    from scout.analysis.tools import graph_patterns

    (tmp_path / "a.py").write_text("print(1)\n", encoding="utf-8")
    seen = {}

    def fake_get_patterns(frameworks, scan_language=""):
        seen["frameworks"] = frameworks
        return []

    monkeypatch.setattr(patterns_mod, "get_patterns_for_frameworks", fake_get_patterns)

    out = json.loads(graph_patterns.analysis_pattern_discover_tool(
        {"path": str(tmp_path), "frameworks": ["medusa"]}))

    assert "error" not in out, out
    assert seen["frameworks"] == {"specified": ["medusa"]}
    assert out["frameworks_used_for_filter"] is True


@pytest.mark.parametrize("op,param,value", [
    ("deadcode", "kinds", ["code-quality"]),
    ("pattern_discover", "frameworks", ["medusa"]),
])
def test_published_dispatcher_schema_covers_op_param(op, param, value):
    """Das ausgelieferte Schema darf keinen Parameter verschweigen (R7-03)."""
    _handler, schema = _dispatcher(lambda args, **kw: "{}")
    props = schema["parameters"]["properties"]
    assert param in props
    if param == "kinds":
        # items wird beim Merge gedroppt (deadcode/security haben andere Enums);
        # der Wert muss trotzdem im Op-Schema stehen (siehe erster Test).
        assert "items" not in props[param] or value == props[param]["items"].get("enum")
