"""Regressionstests Buphunt-Runde 5 — shared-Domain.

R5-20 (Legacy-Root pro Hermes-Home), R5-22 (Reset bei Store-Ausfall),
R5-06/51 (Host-Argument ``args``, Doku-Zahl) und R5-50 (Dispatcher im Hook).
"""

from __future__ import annotations

import json
from pathlib import Path

from scout.shared import memory, usage
from scout.shared import paths as _paths

# ---------------------------------------------------------------------------
# R5-20: Legacy-Root haengt am Hermes-Home
# ---------------------------------------------------------------------------


def test_legacy_root_follows_hermes_home(monkeypatch, tmp_path):
    home = tmp_path / "fremdes-profil"
    monkeypatch.setenv("HERMES_HOME", str(home))

    assert _paths.legacy_root() == home / "data" / "scout"


def test_migration_refuses_legacy_root_outside_home(monkeypatch, tmp_path):
    home = tmp_path / "home"
    legacy = tmp_path / "jemand-anderes" / "data" / "scout"
    (legacy / "bughunt").mkdir(parents=True)
    (legacy / "bughunt" / "s1.json").write_text("{}", encoding="utf-8")
    new_root = home / "plugin-data" / "agentiker-scout"

    monkeypatch.delenv(_paths.ENV_DATA_DIR, raising=False)
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setattr(_paths, "LEGACY_ROOT", legacy)
    monkeypatch.setattr(_paths, "DATA_ROOT", new_root)

    assert _paths.migrate_legacy_root() is None
    assert (legacy / "bughunt" / "s1.json").exists(), "Quelle wurde verschoben/geloescht"
    assert not new_root.exists()


# ---------------------------------------------------------------------------
# R5-22: Store-Ausfall beim Session-Ende setzt die Analyse-Session zurueck
# ---------------------------------------------------------------------------


def test_session_end_resets_analysis_when_store_is_unavailable(monkeypatch):
    monkeypatch.delenv(memory.BACKEND_ENV, raising=False)
    monkeypatch.setattr(memory, "_open_store", lambda *a, **kw: None, raising=True)
    resets: list[bool] = []
    monkeypatch.setattr(memory, "_reset_analysis_session",
                        lambda: resets.append(True), raising=True)

    memory.on_session_end()

    assert resets == [True]


# ---------------------------------------------------------------------------
# R5-06 / R5-51: Host sendet ``args``; Doku zaehlt die Legacy-Namen richtig
# ---------------------------------------------------------------------------


def test_records_op_from_host_args_key(tmp_path, monkeypatch):
    log = tmp_path / "usage.jsonl"
    monkeypatch.setenv(usage.LOG_ENV, str(log))

    usage.on_post_tool_call(tool_name="bughunt", args={"op": "scan"})
    usage.on_post_tool_call(tool_name="research", args='{"op": "save"}')

    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [r["op"] for r in rows] == ["scan", "save"]


def test_legacy_count_in_docstring_matches_registry():
    registry = Path(usage.__file__).resolve().parent.parent / "scout_tool_registry.json"
    data = json.loads(registry.read_text(encoding="utf-8"))
    total = sum(len(entries) for entries in data.values())

    assert total == 51
    assert str(total) in (usage.is_scout_tool.__doc__ or "")


# ---------------------------------------------------------------------------
# R5-50: memory-Hook erkennt die Dispatcher-Namen
# ---------------------------------------------------------------------------


def test_post_tool_call_logs_dispatcher_domain(caplog):
    with caplog.at_level("DEBUG", logger="scout.memory"):
        memory.on_post_tool_call(tool_name="bughunt", args={"op": "scan"})

    messages = [r.getMessage() for r in caplog.records]
    assert any("bughunt" in m and "scan" not in m for m in messages), messages
