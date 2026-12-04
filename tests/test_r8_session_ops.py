"""R1 (0.6.33): eine unlesbare Session-Datei ist keine Sackgasse.

Vorher brach ``save_session`` korrekt ab und ``bug_hunt_list`` nannte den
Grund — aber es gab keine Op, die Datei wegzuraeumen. Jetzt:

* ``bug_hunt_list`` meldet die Datei mit ``loadable: false`` und ``reason``
  (aus ``session_load_error``) statt sie zu unterschlagen,
* ``bug_hunt_delete`` (``bughunt(op='delete')``) loescht sie und reicht die
  Ablehnung eines Pfads ausserhalb des Session-Verzeichnisses als Fehler
  durch,
* ohne ``session_id`` wird nichts geloescht.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scout.bughunt.tools import base as tools_base
from scout.bughunt.tools import session as session_mod


@pytest.fixture
def core(tmp_path, monkeypatch):
    """Frische Core-Module in einem temporaeren Store.

    Wie die ``bh``-Fixture aus ``tests/test_bughunt``: die Handler und der Test
    muessen dieselbe Modulinstanz sehen, auch wenn vorher andere Bughunt-Tests
    ``sys.modules`` umgebaut haben.
    """
    import importlib.util
    import sys
    import types

    plugin_dir = Path(__file__).resolve().parent.parent  # scout/
    core_dir = plugin_dir / "bughunt" / "core"
    data = tmp_path / "data"
    sessions = data / "sessions"
    patterns = data / "patterns"
    for d in (data, sessions, patterns):
        d.mkdir(parents=True, exist_ok=True)

    core_pkg = types.ModuleType("scout.bughunt.core")
    core_pkg.__path__ = [str(core_dir)]
    monkeypatch.setitem(sys.modules, "scout.bughunt.core", core_pkg)

    for sub in ("model", "patterns", "persistence", "tracking"):
        name = f"scout.bughunt.core.{sub}"
        spec = importlib.util.spec_from_file_location(name, core_dir / f"{sub}.py")
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = "scout.bughunt.core"
        monkeypatch.setitem(sys.modules, name, mod)
        spec.loader.exec_module(mod)
        mod.DATA_DIR = data
        mod.SESSIONS_DIR = sessions
        mod.PATTERNS_DIR = patterns
        mod.PLUGIN_DIR = plugin_dir
        setattr(core_pkg, sub, mod)

    facade_name = f"scout.bughunt.bughunt_core.{tmp_path.name}"
    spec = importlib.util.spec_from_file_location(
        facade_name, plugin_dir / "bughunt" / "bughunt_core.py")
    core_module = importlib.util.module_from_spec(spec)
    core_module.__package__ = "scout.bughunt"
    monkeypatch.setitem(sys.modules, facade_name, core_module)
    spec.loader.exec_module(core_module)
    core_module.DATA_DIR = data
    core_module.SESSIONS_DIR = sessions
    core_module.PATTERNS_DIR = patterns
    core_module.PLUGIN_DIR = plugin_dir
    monkeypatch.setattr(tools_base, "_CORE_MODULE", core_module)
    return core_module


def _call(handler, args: dict) -> dict:
    raw = handler(args)
    return json.loads(raw) if isinstance(raw, str) else raw


def _broken(core, sid: str = "broken1") -> Path:
    """Eine Datei, die existiert, aber nicht als Session lesbar ist."""
    path = core.SESSIONS_DIR / f"{sid}.json"
    path.write_bytes(b'{"session_id": "broken1", \xff\xfe')
    return path


# ======================================================================
# R1 — Rundlauf: list zeigt die Datei mit Grund, delete raeumt sie weg
# ======================================================================


def test_roundtrip_list_shows_the_reason_delete_clears_the_store(core):
    path = _broken(core)
    assert path.exists()

    listed = _call(session_mod.bug_hunt_list, {"session_id": "broken1"})
    assert listed["loadable"] is False, listed
    assert listed["reason"], "der Grund darf nicht leer sein"
    assert "unlesbar" in json.dumps(listed, ensure_ascii=False)
    assert listed["findings"] == [], "eine unlesbare Datei hat keine Findings"

    deleted = _call(session_mod.bug_hunt_delete, {"session_id": "broken1"})
    assert deleted["deleted"] is True, deleted
    assert deleted["session_id"] == "broken1"
    assert deleted["reason"], "auch das Loeschen nennt einen Grund"
    assert not path.exists(), "die Datei liegt noch auf der Platte"

    after = _call(session_mod.bug_hunt_list, {"session_id": "broken1"})
    assert after["status"] == "error"
    assert "nicht gefunden" in after["error"]
    assert "loadable" not in after
    # Die Bestandsliste ist leer: der kaputte Eintrag ist weg, kein Rest.
    assert core.list_sessions() == []


def test_delete_of_a_healthy_session_keeps_the_old_behaviour(core):
    session = core.BugHuntSession(project="/p")
    core.save_session(session)
    path = core.SESSIONS_DIR / f"{session.session_id}.json"

    deleted = _call(session_mod.bug_hunt_delete, {"session_id": session.session_id})

    assert deleted["deleted"] is True
    assert not path.exists()
    assert core.load_session(session.session_id) is None


# ======================================================================
# R1 — Sicherheit: ohne ID und ausserhalb des Stores wird nichts geloescht
# ======================================================================


def test_delete_without_session_id_deletes_nothing(core):
    path = _broken(core)

    out = _call(session_mod.bug_hunt_delete, {})

    assert out["status"] == "error"
    assert "session_id" in out["error"]
    assert out["deleted"] is False
    assert path.exists(), "ohne ID darf keine Datei verschwinden"


def test_delete_with_empty_session_id_deletes_nothing(core):
    path = _broken(core)

    out = _call(session_mod.bug_hunt_delete, {"session_id": "   "})

    assert out["status"] == "error"
    assert out["deleted"] is False
    assert path.exists()


@pytest.mark.parametrize("bad", ["../evil", "a/b", "/etc/passwd", "..", "x" * 65])
def test_delete_refuses_paths_outside_the_session_dir(core, bad):
    """Die Ablehnung aus delete_session wird durchgereicht, nicht verschluckt."""
    outside = core.SESSIONS_DIR.parent / "evil.json"
    outside.write_text('{"session_id": "evil"}', encoding="utf-8")

    out = _call(session_mod.bug_hunt_delete, {"session_id": bad})

    assert out["deleted"] is False, out
    assert out["status"] == "error"
    assert "ungueltige session_id" in out["error"] or "Session-Verzeichnis" in out["error"]
    assert outside.exists(), "die Datei ausserhalb des Stores wurde geloescht"


def test_delete_of_a_missing_session_is_not_a_success(core):
    out = _call(session_mod.bug_hunt_delete, {"session_id": "gibtsnicht"})

    assert out["deleted"] is False
    assert out["status"] == "error"
    assert "nicht gefunden" in out["error"]


# ======================================================================
# R1 — der Dispatcher kennt die Op (Schema + Handler, nicht nur die Funktion)
# ======================================================================


def test_dispatcher_exposes_delete_as_an_op(core):
    from scout import _resolve_handler
    from scout.namespaces import build_dispatcher
    from scout.shared.tool_registry import collect

    tools = [t for t in collect() if t.domain == "bughunt"]
    spec = build_dispatcher(
        "bughunt", tools,
        lambda t: _resolve_handler(t.handler_module, t.handler_name))
    ops = spec["schema"]["parameters"]["properties"]["op"]["enum"]
    assert "delete" in ops, "das Op-Enum bewirbt delete nicht"

    path = _broken(core)
    out = _call(spec["handler"], {"op": "delete", "session_id": "broken1"})

    assert out["deleted"] is True, out
    assert not path.exists()
