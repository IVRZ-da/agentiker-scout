"""Review der Wellen 3 und 4 (0.6.33) — die vier Must-fix und die zwei Nits.

Der unabhaengige Reviewer hat mit dem echten Dispatcher gemessen, nicht mit
den Tests. Jeder Test hier bildet einen seiner Betriebsfaelle nach:

* **M1** ``analysis_trend(intent=…)`` verwarf jeden JSON-Treffer, weil der
  Filter ``intent=code`` im Text suchte, der Content aber JSON ist.
* **M2** Ein Pattern, dessen Glob die unlesbare Datei nicht treffen kann,
  bekam ``partial``, weil die Pruefung ueber die Vereinigung der Chunk-Globs
  lief.
* **M3** ``analysis_watch action=list|remove`` war ueber den Dispatcher
  unerreichbar (``path`` stand in ``required``).
* **M4** Die Vorab-Pruefung lief je Glob-Gruppe ueber den ganzen Baum
  (~1,1 s fuer 11 Gruppen auf /home/jo/dev).
* **Nits** unlesbare Sessions waren ueber ``history`` unsichtbar;
  ``_TREND_INTENTS`` kannte die selbst geschriebenen Intents nicht.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scout.analysis.tools.diff_trend_watch import (
    _TREND_INTENTS,
    _hit_matches_intent,
    analysis_trend_tool,
    analysis_watch_tool,
)
from scout.shared import grep_batch as gb


# ---------------------------------------------------------------- M1 (intent)
@pytest.mark.parametrize("hit, intent, expected", [
    # JSON-Content ist der Normalfall im fts5-memory.
    ({"content": '{"intent": "code", "analysis_id": "a-1"}'}, "code", True),
    ({"content": '{"intent": "code", "analysis_id": "a-1"}'}, "architecture", False),
    # Freitext-Form bleibt lesbar.
    ({"content": "analysis intent=code scope=src"}, "code", True),
    ({"content": "analysis intent=code scope=src"}, "deadcode", False),
    # Ohne Deklaration bleibt der Treffer erhalten.
    ({"content": "irgendein analysetext ohne angabe"}, "code", True),
    ({"content": ""}, "code", True),
    # Feld gewinnt gegen Body.
    ({"intent": "report", "content": '{"intent": "code"}'}, "report", True),
])
def test_m1_hit_matches_intent(hit, intent, expected):
    assert _hit_matches_intent(hit, intent) is expected


def test_m1_trend_keeps_json_history(monkeypatch):
    """Der gemessene Fall: 2 Treffer, mit intent-Filter 0 und eine Luegen-Warnung."""
    from scout.shared import memory as memory_mod

    hits = [
        {"content": json.dumps({"analysis_id": "a-code-1", "intent": "code"})},
        {"content": json.dumps({"analysis_id": "a-code-2", "intent": "code"})},
    ]
    monkeypatch.setattr(memory_mod, "search_memory",
                        lambda *a, **k: [dict(h) for h in hits])
    out = json.loads(analysis_trend_tool({"intent": "code"}))
    assert "raw_history" in out, out
    assert "warning" not in out


def test_m1_trend_known_intents_are_accepted():
    """Die selbst geschriebenen Intents duerfen nicht abgelehnt werden."""
    for intent in ("db", "performance", "security", "bug", "web"):
        assert intent in _TREND_INTENTS


# ------------------------------------------------------- M2/M4 (grep_batch)
def _tree(tmp_path: Path) -> Path:
    (tmp_path / "src").mkdir()
    (tmp_path / "lib").mkdir()
    (tmp_path / "src" / "a.py").write_text("needle\n")
    (tmp_path / "src" / "secret.py").write_text("needle\n")
    (tmp_path / "lib" / "b.py").write_text("needle\n")
    os.chmod(tmp_path / "src" / "secret.py", 0)
    return tmp_path


@pytest.mark.skipif(os.geteuid() == 0, reason="root liest alles")
def test_m2_partial_only_for_matching_glob(tmp_path):
    """src/secret.py ist unlesbar — p_lib (lib/**) kann sie nicht treffen."""
    root = _tree(tmp_path)
    try:
        status: dict[str, str] = {}
        gb.grep_batch(
            [
                {"pattern_id": "p_src", "scan_query": "needle",
                 "scan_file_glob": "src/**/*.py"},
                {"pattern_id": "p_lib", "scan_query": "needle",
                 "scan_file_glob": "lib/**/*.py"},
            ],
            str(root), status=status,
        )
    finally:
        os.chmod(root / "src" / "secret.py", 0o600)
    assert status.get("p_src") == "partial", status
    assert "p_lib" not in status, status


@pytest.mark.skipif(os.geteuid() == 0, reason="root liest alles")
def test_m4_one_walk_per_call(tmp_path, monkeypatch):
    """Zwei Glob-Gruppen, ein Walk: scandir(root) darf nur einmal laufen."""
    root = _tree(tmp_path)
    seen: list[str] = []
    real_scandir = os.scandir

    def counting_scandir(path):
        seen.append(str(path))
        return real_scandir(path)

    monkeypatch.setattr(gb.os, "scandir", counting_scandir)
    try:
        gb.grep_batch(
            [
                {"pattern_id": "p_py", "scan_query": "needle",
                 "scan_file_glob": "src/**/*.py"},
                {"pattern_id": "p_js", "scan_query": "needle",
                 "scan_file_glob": "lib/**/*.js"},
            ],
            str(root),
        )
    finally:
        os.chmod(root / "src" / "secret.py", 0o600)
    assert seen.count(str(root)) == 1, seen


# --------------------------------------------------- M3 (analysis_watch)
def test_m3_watch_list_without_path():
    out = json.loads(analysis_watch_tool({"action": "list"}))
    assert out.get("status") != "error", out
    assert "Pflichtparameter" not in json.dumps(out)


def test_m3_watch_remove_without_path_is_not_schema_blocked():
    """remove ohne path darf den Handler erreichen (er meldet dann selbst)."""
    out = json.loads(analysis_watch_tool({"action": "remove", "name": "gibt-es-nicht"}))
    assert "Pflichtparameter: path" not in json.dumps(out), out


# -------------------------------------------------------------- Nit (history)
def test_list_sessions_reports_broken_with_reason(tmp_path, monkeypatch):
    from scout.bughunt.core import persistence as p

    monkeypatch.setattr(p, "SESSIONS_DIR", tmp_path)
    (tmp_path / "good1.json").write_text(json.dumps(
        {"session_id": "good1", "project": "p", "findings": []}))
    (tmp_path / "broken1.json").write_text("{kaputt")

    only_ok = p.list_sessions()
    with_broken = p.list_sessions(include_broken=True)

    assert [s["session_id"] for s in only_ok] == ["good1"]
    broken = next(s for s in with_broken if s["session_id"] == "broken1")
    assert broken["loadable"] is False
    assert broken["reason"]
