"""Runde-4-Fixes, Stufe 2: Import-Heilung und Profilbindung der DB.

R4-23 ein halb geladenes fts5_memory wird verworfen, statt den Prozess zu vergiften.
R4-24 die Store-DB folgt HERMES_HOME, statt in die Produktions-DB zu schreiben.
"""
from __future__ import annotations

import sys
import types

import pytest

from scout.shared import memory


@pytest.fixture()
def clean_modules():
    saved = {k: v for k, v in sys.modules.items() if k.startswith("fts5_memory")}
    for key in list(saved):
        sys.modules.pop(key, None)
    yield
    for key in [k for k in sys.modules if k.startswith("fts5_memory")]:
        sys.modules.pop(key, None)
    sys.modules.update(saved)


def test_store_kwargs_follows_hermes_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    assert memory._store_kwargs() == {"db_path": str(tmp_path / "fts5_memory" / "memory.db")}


def test_store_kwargs_empty_without_hermes_home(monkeypatch):
    monkeypatch.delenv("HERMES_HOME", raising=False)
    assert memory._store_kwargs() == {}


def test_drop_broken_module_removes_partial_package(clean_modules):
    broken = types.ModuleType("fts5_memory")
    broken.__path__ = ["/nonexistent/fts5_memory"]
    sys.modules["fts5_memory"] = broken
    memory._drop_broken_module()
    assert "fts5_memory" not in sys.modules


def test_drop_broken_module_keeps_healthy_package(clean_modules):
    healthy = types.ModuleType("fts5_memory")
    healthy.__path__ = ["/somewhere/fts5_memory"]
    sys.modules["fts5_memory"] = healthy
    sys.modules["fts5_memory.store"] = types.ModuleType("fts5_memory.store")
    memory._drop_broken_module()
    assert sys.modules.get("fts5_memory") is healthy


def test_load_store_cls_recovers_after_partial_install(clean_modules, tmp_path):
    """Erst ein kaputtes Paket (ohne store), dann ein vollstaendiges.

    R5-39: der Test hing an /home/jo/.hermes/plugins und schlug in jedem
    fremden Checkout fehl. Beide Pakete entstehen jetzt in tmp_path.
    """
    fake = tmp_path / "pkg" / "fts5_memory"
    fake.mkdir(parents=True)
    (fake / "__init__.py").write_text("PLUGIN_VERSION = 'fake'", encoding="utf-8")
    good = tmp_path / "good" / "fts5_memory"
    good.mkdir(parents=True)
    (good / "__init__.py").write_text("PLUGIN_VERSION = 'good'", encoding="utf-8")
    (good / "store.py").write_text("class Store:\n    pass\n", encoding="utf-8")
    sys.path.insert(0, str(tmp_path / "pkg"))
    try:
        with pytest.raises(ImportError):
            from fts5_memory.store import Store  # noqa: F401
        sys.path.insert(0, str(tmp_path / "good"))
        store_cls = memory._load_store_cls()
        assert store_cls.__name__ == "Store"
        assert "store" in store_cls.__module__
    finally:
        for entry in (str(tmp_path / "pkg"), str(tmp_path / "good")):
            if entry in sys.path:
                sys.path.remove(entry)


def test_open_store_passes_db_path_from_hermes_home(tmp_path, monkeypatch):
    seen = {}

    class Recorder:
        def __init__(self, **kwargs):
            seen.update(kwargs)

    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setattr(memory, "_load_store_cls", lambda: Recorder)
    store = memory._open_store()
    assert store is not None
    assert seen["db_path"] == str(tmp_path / "fts5_memory" / "memory.db")
    assert "read_only" not in seen
