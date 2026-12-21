"""Repro: analysis(op=deadcode) verliert code_intel-Namespaces (Interop).

Befund aus Bughunt Runde 5: ``analysis(op="deadcode")`` und ``op="security"``
liefern ``Unknown tool: code_unused_finder``.

Ursache: ``PluginContext.dispatch_tool`` ruft
``tools.registry.dispatch(name, args, scope=<eigener Plugin-Scope>)``. Ein
fremdes Plugin-Tool (code_intel) liegt in einem anderen Scope und ist damit
grundsaetzlich nicht erreichbar — jeder Dispatch endet in ``Unknown tool``.
Der Alias existiert, der Fallback laeuft, aber beide Wege laufen in denselben
Scope-Fehler.

Die Tests arbeiten auf einer eigenen ``Registry``-Instanz: der globale
Singleton ist in der Suite durch ``MockRegistry`` ersetzt.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from scout.shared import registry as reg_mod
from scout.shared.registry import Registry


class _FakeHostRegistry:
    """``tools.registry.registry`` — dispatcht ohne Plugin-Scope."""

    def __init__(self, names: set[str]):
        self.names = names
        self.calls: list[str] = []

    def get_entry(self, name: str, *args: Any, **kwargs: Any) -> Any:
        return object() if name in self.names else None

    def dispatch(self, name: str, args: dict, **kwargs: Any) -> Any:
        self.calls.append(name)
        if name not in self.names:
            return f"Unknown tool: {name}"
        return json.dumps({"ok": True, "tool": name, "args": args})


class _ScopedContext:
    """``PluginContext`` — sieht nur den eigenen Plugin-Scope.

    Genau das passiert im Host: ein fremdes Plugin-Tool ist hier nie zu finden.
    """

    def __init__(self) -> None:
        self.calls: list[str] = []

    def dispatch_tool(self, name: str, args: dict, **kwargs: Any) -> Any:
        self.calls.append(name)
        return f"Unknown tool: {name}"


@pytest.fixture()
def host(monkeypatch):
    # Der Legacy-Name ist beim Host gar nicht mehr bekannt; der Scope-Dispatch
    # scheitert fuer jedes fremde Tool.
    known = {"code_search", "code_review", "code_meta", "code_edit"}
    fake_host = _FakeHostRegistry(known)
    ctx = _ScopedContext()
    reg = Registry()
    reg.bind_context(ctx)
    monkeypatch.setattr(reg_mod, "hermes_registry", lambda: fake_host)
    monkeypatch.setattr(reg_mod, "hermes_has_tool", lambda n: False)
    monkeypatch.setattr(reg_mod, "registry", reg, raising=False)
    return reg, fake_host, ctx


def test_legacy_alias_reaches_the_namespace(host):
    reg, fake_host, _ctx = host
    result = reg.dispatch("code_unused_finder", {"path": "/tmp/x", "kinds": ["imports"]})
    assert "Unknown tool" not in str(result), result
    data = json.loads(result)
    assert data["tool"] == "code_review"
    assert data["args"]["op"] == "unused_finder"


def test_dispatch_does_not_use_the_scoped_context(host):
    """Der Scope-Dispatch darf gar nicht erst gefragt werden."""
    reg, fake_host, ctx = host
    reg.dispatch("code_search", {"op": "symbols", "path": "/tmp/x"})
    assert ctx.calls == [], f"ctx.dispatch_tool wurde benutzt: {ctx.calls}"
    assert "code_search" in fake_host.calls


def test_unknown_name_still_reports_unknown(host):
    reg, _fake_host, _ctx = host
    result = reg.dispatch("gibt_es_nicht", {"path": "/tmp/x"})
    assert "Unknown tool" in str(result)


def test_call_tool_direct_used_by_bughunt(host):
    """Der echte Aufrufpfad des Legacy-Alias code_unused_finder (shared.tool_call)."""
    from scout.shared.tool_call import _call_tool_direct

    out = _call_tool_direct("code_unused_finder", path="/tmp/x", kinds=["imports"],
                            max_files=5, timeout=5)
    assert "Unknown tool" not in str(out), out
    assert out.get("tool") == "code_review", out
    assert out["args"]["op"] == "unused_finder"


def test_without_host_registry_the_context_is_used(host, monkeypatch):
    """Ohne Host-Registry bleibt der Context die Rueckfallebene (alter Pfad)."""
    reg, _fake_host, ctx = host
    monkeypatch.setattr(reg_mod, "hermes_registry", lambda: None)
    result = reg.dispatch("code_search", {"op": "symbols"})
    assert ctx.calls == ["code_search"]
    assert "Unknown tool" in str(result)
