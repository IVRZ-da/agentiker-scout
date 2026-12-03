"""Regressionstests Bughunt-Runde 7 — research/shared.

Jeder Test sitzt auf der Ebene, auf der der Befund sass, und ist ohne den
zugehoerigen Fix rot:

  R7-22  research_hooks schrieb Tracker/Partial per ``write_text`` (nicht atomar)
  R7-23  ``research(op="save")`` wurde vom Hook nicht als Save erkannt
  R7-24  ``int(statusCode or 200)``: ``"abc"`` -> ValueError, ``0`` -> 200/ok
  R7-25  ``relevance: null`` riss ``research_save`` mit TypeError ab
  R7-26  ``tags`` als String wurde unnormalisiert gespeichert
  R7-27  ``findings``/``sources``: ``null`` killte search/status/stats/Hook
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Gemeinsame Umgebung: Pfade + Tracker isolieren
# ---------------------------------------------------------------------------


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Patcht alle Pfad-Globals der beteiligten Module auf tmp_path."""
    import scout.research.research_hooks as hooks
    import scout.research.tools.base as base_mod
    import scout.research.tools.crud as crud_mod
    import scout.research.tools.search as search_mod

    plans = tmp_path / "plans"
    results = tmp_path / "results"
    plans.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)

    for mod in (base_mod, crud_mod, search_mod):
        monkeypatch.setattr(mod, "PLANS_DIR", plans, raising=False)
        monkeypatch.setattr(mod, "RESULTS_DIR", results, raising=False)
    monkeypatch.setattr(hooks, "PLANS_DIR", plans, raising=False)
    monkeypatch.setattr(hooks, "RESULTS_DIR", results, raising=False)
    monkeypatch.setattr(hooks, "TRACKER_PATH", tmp_path / "tracker.json", raising=False)
    monkeypatch.setattr(crud_mod, "reset_tracker", lambda rid=None: None)

    yield plans, results


def _write_plan(plans: Path, rid: str = "r-1", **extra) -> dict:
    plan = {
        "id": rid,
        "query": "postgres tuning",
        "depth": 2,
        "status": "planned",
        "created_at": "2026-01-01T10:00:00+00:00",
    }
    plan.update(extra)
    (plans / f"{rid}.json").write_text(json.dumps(plan), encoding="utf-8")
    return plan


def _save(crud, rid: str = "r-1", **args) -> dict:
    payload = {"research_id": rid, "summary": "Zusammenfassung"}
    payload.update(args)
    out = json.loads(crud.research_save(payload))
    # ``research_save`` ueberschreibt ``status`` mit dem Recherche-Status
    # (completed/partial) — Erfolg heisst hier: kein ``error``, ``result`` da.
    assert "result" in out and "error" not in out, out
    return out


# ---------------------------------------------------------------------------
# R7-22: Hook-Schreibpfade sind atomar (kein halbes JSON)
# ---------------------------------------------------------------------------


def test_tracker_is_never_written_directly(env, tmp_path, monkeypatch):
    """Der Tracker wird ueber Tempdatei + os.replace geschrieben.

    Ohne Fix lief ``TRACKER_PATH.write_text`` — der Guard unten schlaegt dann
    fehl, weil direkt auf die Zieldatei geschrieben wird.
    """
    import scout.research.research_hooks as hooks

    target = hooks.TRACKER_PATH
    real_write_text = Path.write_text
    direct = []

    def guard(self, data, *a, **kw):
        if self == target:
            direct.append(self)
        return real_write_text(self, data, *a, **kw)

    monkeypatch.setattr(Path, "write_text", guard)
    hooks.reset_tracker("r-1")

    monkeypatch.setattr(Path, "write_text", real_write_text)
    assert direct == [], "Tracker wurde direkt (nicht atomar) geschrieben"
    assert json.loads(target.read_text(encoding="utf-8"))["research_started"] == "r-1"


def test_concurrent_reader_never_sees_partial_tracker(env, monkeypatch):
    """400 Writes x 20 KB: ein paralleler Leser sieht nie leeres/kaputtes JSON."""
    import scout.research.research_hooks as hooks

    target = hooks.TRACKER_PATH
    hooks.reset_tracker("seed")

    stop = False
    broken: list[str] = []

    def reader() -> None:
        while not stop:
            try:
                raw = target.read_text(encoding="utf-8")
            except (FileNotFoundError, UnicodeDecodeError) as exc:
                broken.append(f"read: {exc}")
                continue
            if not raw:
                broken.append("leer")
                continue
            try:
                json.loads(raw)
            except json.JSONDecodeError as exc:
                broken.append(f"json: {exc}")

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    try:
        for i in range(400):
            hooks._tool_call_tracker["research_started"] = f"r-{i}" + "x" * 20_000
            hooks._save_tracker()
    finally:
        stop = True
        thread.join(timeout=10)
        hooks.reset_tracker(None)

    assert broken == [], f"{len(broken)} kaputte Reads (erste: {broken[:3]})"


def test_session_end_partial_result_is_atomic(env, monkeypatch):
    """Das 'partial'-Ergebnis beim Session-Ende laeuft ueber den atomaren Helper."""
    import scout.research.research_hooks as hooks

    plans, results = env
    _write_plan(plans, "partial-1")
    hooks._tool_call_tracker["research_started"] = "partial-1"
    hooks._tool_call_tracker["research_saved"] = False

    target = results / "partial-1.json"
    real_write_text = Path.write_text
    direct = []

    def guard(self, data, *a, **kw):
        if self == target:
            direct.append(self)
        return real_write_text(self, data, *a, **kw)

    monkeypatch.setattr(Path, "write_text", guard)
    hooks.on_session_end()
    monkeypatch.setattr(Path, "write_text", real_write_text)

    assert direct == [], "Ergebnis wurde direkt (nicht atomar) geschrieben"
    assert json.loads(target.read_text(encoding="utf-8"))["status"] == "partial"


# ---------------------------------------------------------------------------
# R7-23: Save ueber den Dispatcher erkennen
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("tool_name,args", [
    ("research", {"op": "save", "research_id": "r-1"}),
    ("research", {"op": "research_save", "research_id": "r-1"}),
    ("mcp__scout__research", {"op": "save", "research_id": "r-1"}),
    ("research", json.dumps({"op": "save", "research_id": "r-1"})),
])
def test_dispatcher_save_marks_research_saved(tool_name, args, monkeypatch):
    """``research(op="save")`` setzt ``research_saved`` (vorher nur der Literalname)."""
    import scout.research.research_hooks as hooks

    monkeypatch.setattr(hooks, "_save_tracker", lambda: None)
    hooks._tool_call_tracker["research_started"] = "r-1"
    hooks._tool_call_tracker["research_saved"] = False

    kwargs = {"tool_name": tool_name}
    kwargs["args"] = args if isinstance(args, dict) else args
    hooks.on_post_tool_call(**kwargs)

    assert hooks._tool_call_tracker["research_saved"] is True


def test_other_dispatcher_ops_do_not_mark_saved(monkeypatch):
    """``research(op="search")`` ist kein Save — der Tracker bleibt unberuehrt."""
    import scout.research.research_hooks as hooks

    monkeypatch.setattr(hooks, "_save_tracker", lambda: None)
    hooks._tool_call_tracker["research_started"] = "r-1"
    hooks._tool_call_tracker["research_saved"] = False

    hooks.on_post_tool_call(tool_name="research", args={"op": "search", "query": "x"})
    assert hooks._tool_call_tracker["research_saved"] is False


# ---------------------------------------------------------------------------
# R7-24: HTTP-Status robust lesen
# ---------------------------------------------------------------------------


def _scrape(monkeypatch, body: dict):
    from scout.research.fetcher import Fetcher

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=0)
    monkeypatch.setattr(client, "_post", lambda path, payload: {"data": body})
    return client.scrape("https://a.test/seite")


def test_unparsable_status_does_not_raise(monkeypatch):
    """``statusCode="abc"`` warf ValueError und brach die ganze Recherche ab."""
    page = _scrape(monkeypatch, {"markdown": "Inhalt",
                                 "metadata": {"statusCode": "abc"}})
    assert page.status == 0
    assert page.error
    assert page.ok is False


def test_status_zero_is_an_error_not_ok(monkeypatch):
    """``statusCode=0`` (Fetch gescheitert) wurde per ``or 200`` zu ok."""
    page = _scrape(monkeypatch, {"markdown": "Fehlerseite",
                                 "metadata": {"statusCode": 0}})
    assert page.status == 0
    assert page.ok is False
    assert page.error


def test_missing_status_in_existing_metadata_is_ok(monkeypatch):
    """R8-D-06: metadata da, ``statusCode`` fehlt -> Seite war geladen (200).

    Der alte Test verlangte hier 0/Fehler, obwohl die Seite Inhalt hatte und
    ``metadata={}`` schon immer 200 ergab. Firecrawl laesst ``statusCode`` je
    nach Version weg — eine geladene Seite darf kein Fehler sein.
    """
    page = _scrape(monkeypatch, {"markdown": "Inhalt",
                                 "metadata": {"title": "ohne Status"}})
    assert page.status == 200
    assert page.ok is True
    assert page.error == ""


def test_numeric_string_status_is_parsed(monkeypatch):
    page = _scrape(monkeypatch, {"markdown": "ok",
                                 "metadata": {"statusCode": "200"}})
    assert page.status == 200
    assert page.ok is True


def test_search_tolerates_bad_score_and_title(monkeypatch):
    """Ein kaputtes ``score``/``title`` killte die ganze ``search()`` (R7-S3-09)."""
    from scout.research.fetcher import Fetcher

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=0)
    monkeypatch.setattr(client, "_post", lambda path, payload: {"data": {"web": [
        {"url": "https://a.test", "title": {"kaputt": 1}, "score": "hoch"},
        {"url": "https://b.test", "title": "gut", "score": "0.75"},
    ]}})
    hits = client.search("q")

    assert [h.url for h in hits] == ["https://a.test", "https://b.test"]
    assert hits[0].score == 0.0
    assert hits[1].score == 0.75


# ---------------------------------------------------------------------------
# R7-25: relevance null/unlesbar sprengt den Save nicht
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("relevance,expected", [
    (None, 0.5),
    ("hoch", 0.5),
    ("0.9", 0.9),
    (0.25, 0.25),
    (True, 0.5),
])
def test_save_survives_bad_relevance(env, relevance, expected):
    import scout.research.tools.crud as crud

    plans, results = env
    _write_plan(plans)
    out = _save(crud, sources=[{"url": "https://a.test", "relevance": relevance}])

    assert out["result"]["sources"][0]["relevance"] == expected


def test_save_with_null_research_metadata_does_not_raise(env):
    """``null`` fuer research_id/summary kam vom Host — ``.strip()`` warf."""
    import scout.research.tools.crud as crud

    out = json.loads(crud.research_save({"research_id": None, "summary": None}))
    assert out["status"] == "error"
    assert "research_id" in out["error"]


# ---------------------------------------------------------------------------
# R7-26: tags immer als Liste von Strings
# ---------------------------------------------------------------------------


def test_save_normalizes_tags_string(env):
    import scout.research.tools.crud as crud

    plans, results = env
    _write_plan(plans)
    _save(crud, tags="docker, k8s")

    saved = json.loads((results / "r-1.json").read_text(encoding="utf-8"))
    assert saved["tags"] == ["docker", "k8s"]


def test_save_drops_non_string_tags(env):
    import scout.research.tools.crud as crud

    plans, results = env
    _write_plan(plans)
    _save(crud, tags=["docker", 3, None, "", {"a": 1}, "docker"])

    saved = json.loads((results / "r-1.json").read_text(encoding="utf-8"))
    assert saved["tags"] == ["docker"]


def test_tag_filter_matches_string_tags_document(env):
    """Ein Dokument mit ``tags`` als String war fuer den Filter unsichtbar."""
    import scout.research.tools.search as search_mod

    _plans, results = env
    (results / "r-1.json").write_text(json.dumps({
        "id": "r-1", "query": "postgres", "summary": "x",
        "tags": "docker, k8s", "status": "completed",
        "findings": [], "sources": [], "saved_at": "2026-01-01T10:00:00+00:00",
    }), encoding="utf-8")

    out = json.loads(search_mod.research_search({"tags": ["k8s"]}))
    assert out["status"] == "ok"
    assert [r["research_id"] for r in out["results"]] == ["r-1"]


# ---------------------------------------------------------------------------
# R7-27: null-Listen beim Laden normalisieren (search/status/stats/Hook)
# ---------------------------------------------------------------------------


def _write_null_result(results: Path) -> None:
    (results / "r-null.json").write_text(json.dumps({
        "id": "r-null",
        "query": "postgres tuning",
        "summary": "Zusammenfassung",
        "findings": None,
        "sources": None,
        "tags": None,
        "status": "completed",
        "saved_at": "2026-01-01T10:00:00+00:00",
    }), encoding="utf-8")


def test_search_survives_null_findings(env):
    import scout.research.tools.search as search_mod

    _plans, results = env
    _write_null_result(results)

    out = json.loads(search_mod.research_search({"query": "postgres"}))
    assert out["status"] == "ok"
    assert out["results"][0]["findings_count"] == 0


def test_status_survives_null_findings(env):
    import scout.research.tools.search as search_mod

    _plans, results = env
    _write_null_result(results)

    out = json.loads(search_mod.research_status({"research_id": "r-null"}))
    assert "error" not in out
    assert out["findings_count"] == 0


def test_stats_survives_null_findings(env):
    import scout.research.tools.search as search_mod

    _plans, results = env
    _write_null_result(results)

    out = json.loads(search_mod.research_stats({}))
    assert out["status"] == "ok"


def test_hook_loader_survives_null_findings(env):
    import scout.research.research_hooks as hooks

    _plans, results = env
    _write_null_result(results)

    results_list = hooks._load_all_results()
    assert len(results_list) == 1
    assert results_list[0]["findings_count"] == 0
    assert results_list[0]["sources_count"] == 0


def test_read_json_keeps_missing_fields_missing(tmp_path):
    """Plaene haben kein ``findings`` — Normalisierung erfindet keine Felder."""
    import scout.research.tools.base as base_mod

    path = tmp_path / "plan.json"
    path.write_text(json.dumps({"id": "p-1", "query": "q"}), encoding="utf-8")

    data = base_mod._read_json(path)
    assert "findings" not in data
    assert "tags" not in data
