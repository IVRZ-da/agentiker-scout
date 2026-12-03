"""Persistenz in das fts5-memory.

gate-allow-honcho: Ersatz fuer das frueher genutzte externe Memory-Modul.
"""

from __future__ import annotations

import json

import pytest

from scout.shared import memory


class FakeStore:
    def __init__(self) -> None:
        self.added: list[dict] = []
        self.searches: list[tuple] = []
        self.closed = False
        self.fail = False
        self.stats_calls = 0

    def add(self, content, source="manual", origin="", scope="", skill=""):
        if self.fail:
            raise RuntimeError("DB gesperrt")
        self.added.append({"content": content, "source": source,
                           "origin": origin, "scope": scope})
        return len(self.added)

    def replace_origins(self, mapping, seen=None):
        # A7-Rest: analysis schreibt ueber replace_origins (Supersede).
        if self.fail:
            raise RuntimeError("DB gesperrt")
        added = 0
        for origin, items in mapping.items():
            for item in items:
                self.add(item.get("content", ""), source=item.get("source", "manual"),
                         origin=origin, scope=item.get("scope", ""))
                added += 1
        return {"added": added, "removed": 0, "superseded": 0, "reactivated": 0}

    def search(self, query, limit=6, scope="", skill="", include_superseded=False):
        self.searches.append((query, scope, limit))
        return [{"content": "treffer", "scope": scope}]

    def stats(self):
        # A5: memory_available() muss die DB wirklich anfassen, nicht nur das
        # Store-Objekt konstruieren (__init__ verbindet nicht).
        self.stats_calls += 1
        if self.fail:
            raise RuntimeError("DB nicht lesbar")
        return {"count": 0}

    def close(self):
        self.closed = True


@pytest.fixture()
def fake_store(monkeypatch):
    store = FakeStore()
    monkeypatch.setattr(memory, "_open_store", lambda read_only=False: store)
    return store


class _FakeBughuntSession:
    """Minimales Session-Objekt mit derselben Schnittstelle wie BugHuntSession."""

    def __init__(self, session_id: str = "s1", severities: tuple[str, ...] = ("P1",)):
        self._data = {
            "session_id": session_id,
            "findings": [{"severity": s} for s in severities],
        }

    def to_dict(self) -> dict:
        return self._data


def _fake_bughunt_session():
    return _FakeBughuntSession()


def test_persist_uses_scope_origin_and_source(fake_store):
    assert memory.persist("bughunt", {"session_id": "abc", "findings_count": 3},
                          store=fake_store) is True
    entry = fake_store.added[0]
    assert entry["scope"] == "bughunt"
    assert entry["source"] == "memory"
    assert entry["origin"] == "scout/bughunt/abc"
    assert json.loads(entry["content"])["findings_count"] == 3


def test_backend_off_writes_nothing(fake_store, monkeypatch):
    monkeypatch.setenv(memory.BACKEND_ENV, "off")
    assert memory.persist("analysis", {"intent": "x"}, store=fake_store) is False
    assert fake_store.added == []


def test_persist_without_store_is_false(monkeypatch):
    monkeypatch.delenv(memory.BACKEND_ENV, raising=False)
    monkeypatch.setattr(memory, "_open_store", lambda read_only=False: None)
    assert memory.persist("research", {"query": "q"}) is False


def test_store_failure_does_not_raise(fake_store):
    fake_store.fail = True
    assert memory.persist("bughunt", {"session_id": "x"}, store=fake_store) is False


def test_on_session_end_persists_all_three(monkeypatch, fake_store):
    monkeypatch.setattr(memory, "_get_analysis_session", lambda: {"intent": "review", "findings_count": 2})
    # persist_bughunt liest das Session-Objekt (einziger Weg zu den Daten)
    monkeypatch.setattr(memory, "_get_bughunt_session_obj", lambda: _fake_bughunt_session())
    monkeypatch.setattr(memory, "_get_research_session", lambda: {"research_id": "r1", "query": "q"})

    memory.on_session_end()

    scopes = {e["scope"] for e in fake_store.added}
    assert scopes == {"analysis", "bughunt", "research"}
    assert fake_store.closed is True


def test_on_session_end_skips_inactive_sessions(monkeypatch, fake_store):
    monkeypatch.setattr(memory, "_get_analysis_session", lambda: None)
    monkeypatch.setattr(memory, "_get_bughunt_session", lambda: None)
    monkeypatch.setattr(memory, "_get_bughunt_session_obj", lambda: None)
    monkeypatch.setattr(memory, "_get_research_session", lambda: None)
    memory.on_session_end()
    assert fake_store.added == []


def test_on_session_end_off_does_not_open_store(monkeypatch):
    monkeypatch.setenv(memory.BACKEND_ENV, "off")
    monkeypatch.setattr(memory, "_open_store",
                        lambda: pytest.fail("Store darf bei off nicht geoeffnet werden"))
    memory.on_session_end()


def test_own_store_is_closed(monkeypatch):
    store = FakeStore()
    monkeypatch.setattr(memory, "_open_store", lambda: store)
    memory.persist("analysis", {"intent": "x"})
    assert store.closed is True


def test_search_memory_passes_scope(fake_store):
    hits = memory.search_memory("n1 query", scope="research", limit=3)
    assert hits and fake_store.searches == [("n1 query", "research", 3)]
    assert fake_store.closed is True


def test_memory_available_reads_and_closes_the_store(fake_store):
    """A5: True nur nach echtem Zugriff — nicht nach blosser Konstruktion."""
    assert memory.memory_available() is True
    assert fake_store.stats_calls == 1, "memory_available hat die DB nie angefasst"
    assert fake_store.closed is True, "memory_available liess den Store offen"


def test_memory_available_false_when_store_unreadable(fake_store):
    fake_store.fail = True
    assert memory.memory_available() is False
    assert fake_store.closed is True


def test_memory_available_off_opens_nothing(monkeypatch):
    monkeypatch.setenv(memory.BACKEND_ENV, "off")
    monkeypatch.setattr(memory, "_open_store", lambda read_only=False: pytest.fail(
        "bei off darf kein Store geoeffnet werden"))
    assert memory.memory_available() is False


def test_unknown_backend_falls_back_to_fts5(monkeypatch):
    monkeypatch.setenv(memory.BACKEND_ENV, "Vorgaenger")
    assert memory.backend() == "fts5"


def test_empty_backend_uses_default(monkeypatch):
    monkeypatch.setenv(memory.BACKEND_ENV, "   ")
    assert memory.backend() == memory.DEFAULT_BACKEND


def test_close_error_does_not_raise(fake_store):
    def boom():
        raise RuntimeError("close kaputt")

    fake_store.close = boom
    assert memory.persist("analysis", {"intent": "x"}) is True


def test_search_error_returns_empty(fake_store):
    def boom(*args, **kwargs):
        raise RuntimeError("db weg")

    fake_store.search = boom
    assert memory.search_memory("n1") == []


def test_off_blocks_search(monkeypatch):
    monkeypatch.setenv(memory.BACKEND_ENV, "off")
    monkeypatch.setattr(memory, "_open_store", lambda read_only=False: pytest.fail(
        "bei off darf kein Store geoeffnet werden"))
    assert memory.search_memory("n1") == []


def test_analysis_getter_reads_real_session():
    """Der Getter liest die echte AnalysisSession — nicht ein Fake-Modul."""
    from scout.analysis.analysis_session import _analysis_session

    _analysis_session.reset()
    _analysis_session.start("code", "Test")
    try:
        data = memory._get_analysis_session()
        assert data is not None, "aktive Session wurde nicht erkannt"
        assert data["intent"] == "code"
        assert data["findings_count"] == 0
        assert data["tools_used"] == 0
    finally:
        _analysis_session.reset()


def test_analysis_getter_none_when_inactive():
    from scout.analysis.analysis_session import _analysis_session

    _analysis_session.reset()
    assert memory._get_analysis_session() is None


def test_bughunt_summary_from_real_session_object():
    from scout.bughunt.core.model import BugHuntSession

    session = BugHuntSession.from_dict({
        "session_id": "real-1", "project": "/tmp",
        "findings": [
            {"id": "1", "title": "x", "severity": "P2", "status": "open"},
            {"id": "2", "title": "y", "severity": "P1", "status": "open"},
        ],
    })
    summary = memory._bughunt_summary(session)
    assert summary is not None
    assert summary["session_id"] == "real-1"
    assert summary["findings_count"] == 2
    assert summary["severity"] == "P1", "hoechste Schwere muss gewinnen"


def test_bughunt_summary_handles_none():
    assert memory._bughunt_summary(None) is None


def test_on_session_end_writes_analysis_from_real_session(monkeypatch, fake_store):
    """Ende-zu-Ende: echte AnalysisSession → Eintrag im Store."""
    from scout.analysis.analysis_session import _analysis_session

    monkeypatch.setattr(memory, "_get_bughunt_session_obj", lambda: None)
    monkeypatch.setattr(memory, "_get_research_session", lambda: None)
    _analysis_session.reset()
    _analysis_session.start("performance", "Test")
    try:
        memory.on_session_end()
    finally:
        _analysis_session.reset()

    scopes = [entry["scope"] for entry in fake_store.added]
    assert "analysis" in scopes, "Analyse-Session wurde nicht persistiert"
    stored = json.loads([e for e in fake_store.added if e["scope"] == "analysis"][0]["content"])
    assert stored["intent"] == "performance"


def test_real_store_roundtrip(tmp_path):
    """Echte fts5-API auf einer Wegwerf-DB: schreiben, suchen, schliessen."""
    store_mod = pytest.importorskip("fts5_memory.store")
    store = store_mod.Store(db_path=str(tmp_path / "memory.db"))
    try:
        assert memory.persist("bughunt", {"session_id": "roundtrip", "findings_count": 7},
                              store=store) is True
        hits = store.search("findings_count", scope="bughunt")
        assert hits, "geschriebener Eintrag nicht auffindbar"
        assert json.loads(hits[0]["content"])["session_id"] == "roundtrip"
    finally:
        store.close()

def test_domains_persist_end_to_end(tmp_path):
    """A1/A2/A3 aus Runde 2: analysis und research schreiben wirklich.

    Frischprozess, weil der laufende Prozess Module cachet und die
    Session-Singletons teilt — genau deshalb blieben diese Loecher unentdeckt.
    """
    import os
    import subprocess
    import sys
    from pathlib import Path

    plugin_root = Path(__file__).resolve().parent.parent
    script = plugin_root / "tests" / "test_bughunt" / "e2e_domains.py"
    data_dir = tmp_path / "data"
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env.update({
        "PYTHONPATH": str(plugin_root.parent),
        "SCOUT_DATA_DIR": str(data_dir),
        "SCOUT_MEMORY_BACKEND": "fts5",
    })
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True, timeout=180, env=env,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS" in result.stdout


def test_analysis_write_supersedes_the_previous_state(tmp_path):
    """A7-Rest: ein neuer Turn-Stand ersetzt den alten statt ihn zu verdoppeln."""
    from fts5_memory.store import Store

    import scout.shared.memory as memory_mod
    from scout.analysis.analysis_session import _analysis_session

    db = tmp_path / "supersede.db"
    store = Store(db_path=db)
    try:
        _analysis_session.reset()
        _analysis_session.start("code", "erste Anfrage")
        assert memory_mod.persist_analysis(store=store) is True
        assert len(Store(db_path=db).search("analysis", limit=10, scope="analysis")) == 1

        # Neuer Stand derselben Session: der alte wird geschlossen (valid_until).
        _analysis_session.tools_used.append("code_search")
        assert memory_mod.persist_analysis(store=store) is True
        hits = Store(db_path=db).search("analysis", limit=10, scope="analysis")
        assert len(hits) == 1, hits
        # tools_used ist die Anzahl, nicht die Namen — der neue Stand hat 1.
        assert '"tools_used": 1' in hits[0]["content"]
        _analysis_session.reset()
    finally:
        store.close()


# ======================================================================
# R3-25: Store-Import im Gateway-Kontext (Plugin-Ordner steht nicht in sys.path)
# ======================================================================


def _gateway_like(monkeypatch, home):
    """sys.path/HERMES_HOME so setzen, wie der Hermes-Plugin-Loader sie hinterlaesst.

    Der Loader importiert Plugins ueber eigene Specs; der Ordner mit
    ``fts5_memory`` landet nicht in ``sys.path``. Genau dieser Zustand wird
    hier hergestellt: kein Pfad, unter dem ``fts5_memory`` auffindbar ist.
    """
    import sys
    from pathlib import Path

    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setattr(Path, "home", lambda: home.parent / "nohome")
    for name in ("fts5_memory", "fts5_memory.store"):
        monkeypatch.delitem(sys.modules, name, raising=False)

    safe = []
    for entry in sys.path:
        try:
            if (Path(entry) / "fts5_memory").exists():
                continue
        except (OSError, TypeError):
            pass
        safe.append(entry)
    monkeypatch.setattr(sys, "path", safe)


def _fake_plugin_package(home):
    """Minimales ``fts5_memory``-Paket im Plugin-Ordner anlegen."""
    from pathlib import Path

    pkg = Path(home) / "plugins" / "fts5_memory"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "store.py").write_text(
        "class Store:\n"
        "    def __init__(self, db_path=None, read_only=False):\n"
        "        self.db_path = db_path\n"
        "        self.read_only = read_only\n"
        "    def close(self):\n"
        "        pass\n",
        encoding="utf-8",
    )
    return pkg


def test_load_store_cls_falls_back_to_plugin_root(tmp_path, monkeypatch):
    """R3-25: ohne Zweitversuch waere die Persistenz im Gateway komplett tot."""
    import importlib.util
    import sys

    home = tmp_path / "hermes"
    _fake_plugin_package(home)
    _gateway_like(monkeypatch, home)
    assert importlib.util.find_spec("fts5_memory") is None  # Precondition

    Store = memory._load_store_cls()

    assert Store.__module__ == "fts5_memory.store"
    assert str(home / "plugins") in sys.path


def test_open_store_uses_plugin_fallback_and_passes_read_only(tmp_path, monkeypatch):
    home = tmp_path / "hermes"
    _fake_plugin_package(home)
    _gateway_like(monkeypatch, home)
    monkeypatch.delenv(memory.BACKEND_ENV, raising=False)

    assert memory._open_store(read_only=True).read_only is True
    assert memory._open_store().read_only is False


def test_load_store_cls_without_package_raises_and_open_store_returns_none(tmp_path, monkeypatch):
    home = tmp_path / "hermes-ohne-plugin"
    (home / "plugins").mkdir(parents=True)
    _gateway_like(monkeypatch, home)

    with pytest.raises(ImportError, match="fts5_memory nicht importierbar"):
        memory._load_store_cls()
    assert memory._open_store() is None
