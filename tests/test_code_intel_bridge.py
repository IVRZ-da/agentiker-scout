"""Bruecke Scout -> code_intel.

Der Bug, den diese Tests festnageln: Scout sendete ``_raw=True``, der
Namespace-Dispatcher kannte das Argument nicht, lieferte ein Rich-Panel und
``_summarize_symbols`` bekam einen String — jede Analyse war leer, ohne Fehler.

Seit code_intel 0.6.42 heisst der Schalter ``format="json"``. Scout sendet ihn
zuerst und faellt bei Bedarf stufenweise auf ``_raw=True`` und dann auf gar
nichts zurueck (Legacy-Modus ``CODE_INTEL_NAMESPACES=0``).
"""

from __future__ import annotations

import pytest

from scout.shared import registry as registry_mod
from scout.shared import tool_alias
from scout.shared import tool_call as base

SYMBOLS_JSON = '{"status": "ok", "symbols": [{"name": "x", "kind": "function", "line": 1}]}'


@pytest.fixture
def captured(monkeypatch):
    """registry.dispatch abfangen; Alias-Praedikat kennt nur die Dispatcher.

    Wichtig: ``resolve_tool_call`` schreibt **nicht** um, wenn der alte
    Einzelname noch registriert ist (Legacy-Modus). Das Praedikat muss also
    die Wahrheit abbilden — nur die sieben Dispatcher existieren.
    """
    calls: list[tuple[str, dict]] = []

    def fake_dispatch(name, args, **kwargs):
        calls.append((name, dict(args)))
        return SYMBOLS_JSON

    dispatchers = {
        "code_search", "code_lsp", "code_graph", "code_edit",
        "code_review", "code_git", "code_meta",
    }
    monkeypatch.setattr(registry_mod.registry, "dispatch", fake_dispatch)
    monkeypatch.setattr(
        tool_alias, "registry_is_available", lambda: (lambda tool: tool in dispatchers)
    )
    return calls


def test_call_tool_sends_format_json(captured):
    result = base._call_tool("code_symbols", path="a.py", kind="all", max_results=200)
    assert captured, "dispatch wurde nicht aufgerufen"
    _, args = captured[0]
    assert args.get("format") == "json"
    assert "_raw" not in args
    assert result["symbols"][0]["name"] == "x"


def test_call_tool_direct_sends_format_json(captured):
    base._call_tool_direct("code_symbols", path="a.py")
    _, args = captured[0]
    assert args.get("format") == "json"


def test_alias_rewrites_legacy_name(captured):
    base._call_tool("code_symbols", path="a.py")
    name, args = captured[0]
    assert name == "code_search"
    assert args.get("op") == "symbols"


def test_fallback_to_raw_when_format_unknown(monkeypatch):
    """code_intel < 0.6.42: 'format' unbekannt -> _raw nachreichen."""
    seen: list[dict] = []

    def fake_dispatch(name, args, **kwargs):
        seen.append(dict(args))
        if "format" in args:
            return "TypeError: got an unexpected keyword argument 'format'"
        return SYMBOLS_JSON

    monkeypatch.setattr(registry_mod.registry, "dispatch", fake_dispatch)
    monkeypatch.setattr(tool_alias, "registry_is_available", lambda: (lambda tool: True))

    result = base._call_tool("code_symbols", path="a.py")
    assert len(seen) == 2
    assert seen[0].get("format") == "json"
    assert seen[1].get("_raw") is True
    assert "format" not in seen[1]
    assert result["symbols"][0]["name"] == "x"


def test_fallback_removes_both_switches(monkeypatch):
    """Tool kennt weder format noch _raw: dritter Versuch ohne Schalter."""
    seen: list[dict] = []

    def fake_dispatch(name, args, **kwargs):
        seen.append(dict(args))
        if "format" in args:
            return "TypeError: got an unexpected keyword argument 'format'"
        if "_raw" in args:
            return "TypeError: got an unexpected keyword argument '_raw'"
        return SYMBOLS_JSON

    monkeypatch.setattr(registry_mod.registry, "dispatch", fake_dispatch)
    monkeypatch.setattr(tool_alias, "registry_is_available", lambda: (lambda tool: True))

    result = base._call_tool("code_symbols", path="a.py")
    assert len(seen) == 3
    assert "format" not in seen[2] and "_raw" not in seen[2]
    assert result["symbols"][0]["name"] == "x"


def test_caller_supplied_format_wins(monkeypatch):
    """Ein Aufrufer, der format selbst setzt, wird nicht ueberschrieben."""
    seen: list[dict] = []

    def fake_dispatch(name, args, **kwargs):
        seen.append(dict(args))
        return SYMBOLS_JSON

    monkeypatch.setattr(registry_mod.registry, "dispatch", fake_dispatch)
    monkeypatch.setattr(tool_alias, "registry_is_available", lambda: (lambda tool: True))

    base._call_tool("code_symbols", path="a.py", format="panel")
    assert seen[0]["format"] == "panel"
    assert "_raw" not in seen[0]
