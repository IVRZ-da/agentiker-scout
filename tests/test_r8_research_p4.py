"""Runde 8, P4-Gruppe D (research): D-13 bis D-17 und D-20.

Je Befund ein Test. Die Befunde stammen aus ``befund-d.md``:

* D-13 ``_write_json`` verbreiterte Dateirechte (0600 → 0664), weil ``os.replace``
  die Tempdatei mit Default-Umask einsetzt.
* D-14 ``_write_json`` ersetzte ein Symlink-Ziel durch eine regulaere Datei.
* D-15 nach SIGKILL blieb eine ``.tmp``-Leiche liegen, die nie aufgeraeumt wurde.
* D-16 ``NaN``/``Infinity`` landeten als ungueltiges JSON in der Ergebnisdatei.
* D-17 ``_auto_synth_triggered`` ueberlebte ``reset_tracker``.
* D-20 eine gedeckte *laengere* Schwester-Teilfrage loeschte die Luecke der
  kuerzeren (Praefix-Regel).

Alle Tests laufen offline und ausschliesslich in ``tmp_path``.
"""

from __future__ import annotations

import json
import os
import stat
import time
from types import SimpleNamespace

import pytest

from scout.research import research_hooks as hooks
from scout.research.orchestrator import Finding, _gap_messages
from scout.research.tools import base as base_mod
from scout.research.tools import crud as crud_mod

# ---------------------------------------------------------------------------
# Helfer
# ---------------------------------------------------------------------------

def _strict_json(text: str):
    """``json.loads`` mit RFC-8259-Pruefung.

    Python akzeptiert ``NaN``/``Infinity`` als Extension; Node, jq und Browser
    nicht. ``parse_constant`` wird genau fuer diese drei Token aufgerufen — hier
    ist das ein Fehler und kein Wert.
    """
    def _reject(token: str):
        raise AssertionError(f"ungueltiges JSON: {token} ist kein JSON-Wert")

    return json.loads(text, parse_constant=_reject)


def _mode(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


@pytest.fixture
def crud_env(tmp_path, monkeypatch):
    """crud mit tmp-Verzeichnissen und stillem Tracker."""
    plans = tmp_path / "plans"
    results = tmp_path / "results"
    plans.mkdir()
    results.mkdir()
    monkeypatch.setattr(crud_mod, "PLANS_DIR", plans)
    monkeypatch.setattr(crud_mod, "RESULTS_DIR", results)
    monkeypatch.setattr(crud_mod, "reset_tracker", lambda rid=None: None)
    return crud_mod, plans, results


@pytest.fixture
def hook_env(tmp_path, monkeypatch):
    """Hooks mit isoliertem Tracker (Datei + Speicher)."""
    results = tmp_path / "results"
    plans = tmp_path / "plans"
    results.mkdir()
    plans.mkdir()
    tracker_file = tmp_path / "tracker.json"
    monkeypatch.setattr(hooks, "RESULTS_DIR", results, raising=True)
    monkeypatch.setattr(hooks, "PLANS_DIR", plans, raising=True)
    monkeypatch.setattr(hooks, "TRACKER_PATH", tracker_file, raising=True)

    saved = dict(hooks._tool_call_tracker)
    hooks._tool_call_tracker.clear()
    hooks._tool_call_tracker.update({
        "firecrawl_calls": [], "research_started": None, "research_saved": False,
    })
    try:
        yield tracker_file, results
    finally:
        hooks._tool_call_tracker.clear()
        hooks._tool_call_tracker.update(saved)


def _save(crud_mod, plans, rid: str, **args) -> dict:
    (plans / f"{rid}.json").write_text(json.dumps({
        "id": rid, "query": "R8 P4 Test", "depth": 1,
        "created_at": "2026-12-04T00:00:00+00:00",
    }))
    payload = {"research_id": rid, "summary": "Zusammenfassung", **args}
    return json.loads(crud_mod.research_save(payload))


# ---------------------------------------------------------------------------
# D-13 — Rechte bleiben erhalten, neue Dateien sind 0600
# ---------------------------------------------------------------------------

def test_d13_write_json_keeps_file_mode(tmp_path):
    existing = tmp_path / "geschuetzt.json"
    existing.write_text("{}")
    os.chmod(existing, 0o600)

    base_mod._write_json(existing, {"stand": 2})

    assert _strict_json(existing.read_text()) == {"stand": 2}
    assert _mode(existing) == 0o600, (
        f"Rechte verbreitert: {oct(_mode(existing))} statt 0o600"
    )

    fresh = tmp_path / "neu.json"
    base_mod._write_json(fresh, {"stand": 1})

    assert _mode(fresh) == 0o600, (
        f"neue Ergebnisdatei mit {oct(_mode(fresh))} statt 0o600 angelegt"
    )


# ---------------------------------------------------------------------------
# D-14 — Symlink bleibt Symlink, das Ziel bekommt den Inhalt
# ---------------------------------------------------------------------------

def test_d14_symlink_target_gets_the_content(tmp_path):
    real_dir = tmp_path / "volume"
    real_dir.mkdir()
    real = real_dir / "x.json"
    real.write_text(json.dumps({"real": 1}))

    results = tmp_path / "results"
    results.mkdir()
    link = results / "x.json"
    link.symlink_to(real)
    assert link.is_symlink()

    base_mod._write_json(link, {"neu": 2})

    assert link.is_symlink(), "os.replace hat den Symlink durch eine Datei ersetzt"
    assert _strict_json(real.read_text()) == {"neu": 2}, "Ziel behielt den alten Stand"
    assert _strict_json(link.read_text()) == {"neu": 2}


# ---------------------------------------------------------------------------
# D-15 — verwaiste .tmp derselben Datei wird aufgeraeumt
# ---------------------------------------------------------------------------

def test_d15_stale_tmp_of_same_target_is_removed(tmp_path):
    target = tmp_path / "r.json"
    # 2 h alter "SIGKILL-Rest" — aelter als jede sinnvolle Aufraeum-Schwelle,
    # aber ohne die Konstante des Fixes zu importieren (Rot-Beleg soll eine
    # echte Assertion zeigen, keinen AttributeError).
    old = time.time() - 7200

    stale = tmp_path / f".{target.name}.{os.getpid()}.deadbeef.tmp"
    stale.write_text('{\n  "halb": "zzz')
    os.utime(stale, (old, old))

    running = tmp_path / f".{target.name}.{os.getpid() + 1}.cafebabe.tmp"
    running.write_text("laeuft noch")

    foreign = tmp_path / ".andere.json.1.ffffffff.tmp"
    foreign.write_text("fremd")
    os.utime(foreign, (old, old))

    base_mod._write_json(target, {"ok": True})

    assert _strict_json(target.read_text()) == {"ok": True}
    assert not stale.exists(), "Temp-Leiche nach SIGKILL blieb liegen"
    assert running.exists(), "juengere Tempdatei eines laufenden Writers geloescht"
    assert foreign.exists(), "fremde Datei geloescht"


# ---------------------------------------------------------------------------
# D-16 — kein NaN/Infinity in der Ergebnisdatei
# ---------------------------------------------------------------------------

def test_d16_non_finite_numbers_never_reach_the_file(crud_env, tmp_path):
    crud_mod, plans, results = crud_env

    assert crud_mod._as_relevance(float("nan")) == 0.5
    assert crud_mod._as_relevance("inf") == 0.5
    assert crud_mod._as_relevance("-Infinity") == 0.5

    result = _save(
        crud_mod, plans, "d16",
        findings=[{"finding": "A", "sources": ["https://a.example"]}],
        sources=[
            {"url": "https://nan.example", "relevance": "nan"},
            {"url": "https://inf.example", "relevance": float("inf")},
        ],
    )
    assert "error" not in result

    stored_text = (results / "d16.json").read_text()
    stored = _strict_json(stored_text)  # rot, solange NaN in der Datei steht
    assert [s["relevance"] for s in stored["sources"]] == [0.5, 0.5]

    # Letzte Sperre: auch ein NaN, das an _as_relevance vorbei kommt (z. B. aus
    # einem anderen Feld), macht die Datei nicht kaputt.
    direct = tmp_path / "direkt.json"
    base_mod._write_json(direct, {"x": float("nan"), "y": [float("-inf"), 1.5]})
    parsed = _strict_json(direct.read_text())
    assert parsed["x"] is None
    assert parsed["y"] == [None, 1.5]


# ---------------------------------------------------------------------------
# D-17 — reset_tracker loescht den Auto-Synthese-Hinweis
# ---------------------------------------------------------------------------

def test_d17_reset_tracker_clears_auto_synth_flag(hook_env, monkeypatch):
    tracker_file, _results = hook_env
    monkeypatch.setattr(hooks, "_memory_available", lambda: False, raising=True)

    # Alt-Datei aus 0.6.31: das Laufzeit-Flag stand mit in der Datei.
    tracker_file.write_text(json.dumps({
        "firecrawl_calls": [], "research_started": "alt",
        "research_saved": True, "_auto_synth_triggered": True,
    }))
    hooks._load_tracker()
    assert "_auto_synth_triggered" not in hooks._tool_call_tracker, (
        "Laufzeit-Flag aus der Datei geladen"
    )

    hooks._tool_call_tracker.update({
        "research_started": "alt",
        "research_saved": True,
        "_auto_synth_triggered": True,
    })
    hooks._save_tracker()
    hooks.reset_tracker("neu")

    assert "_auto_synth_triggered" not in hooks._tool_call_tracker
    on_disk = json.loads(tracker_file.read_text())
    assert "_auto_synth_triggered" not in on_disk, "Laufzeit-Flag wird persistiert"

    # Die naechste Recherche zeigt den Hinweis der alten nicht mehr.
    hooks._tool_call_tracker["research_saved"] = True
    context = hooks.on_pre_llm_call(user_message="")
    assert context is not None and "neu" in context
    assert "Auto-Synthese" not in context


# ---------------------------------------------------------------------------
# D-20 — keine Praefix-Deckung durch Schwester-Teilfragen
# ---------------------------------------------------------------------------

def test_d20_covered_sister_question_does_not_cover_prefix_gap():
    short = "Vergleich HNSW Index gegen IVF Speicherverbrauch"
    long = "Vergleich HNSW Index gegen IVF Speicherverbrauch 2026 Messwerte"
    plan = SimpleNamespace(sub_queries=[short, long])

    only_long_covered = [Finding(text="Passage zur Messung", sources=["u1"], query=long)]
    gaps = _gap_messages(plan, only_long_covered, {long})

    assert len(gaps) == 1, (
        f"kuerzere Teilfrage galt als gedeckt, obwohl es keine Passage gibt: {gaps}"
    )
    assert short in gaps[0]

    # Gegenprobe: echte Deckung schliesst die Luecke weiterhin.
    both_covered = [
        Finding(text="Passage A", sources=["u1"], query=short),
        Finding(text="Passage B", sources=["u2"], query=long),
    ]
    assert _gap_messages(plan, both_covered, {short, long}) == []

    # Gegenprobe: nichts gedeckt -> zwei Luecken.
    assert len(_gap_messages(plan, [], set())) == 2
