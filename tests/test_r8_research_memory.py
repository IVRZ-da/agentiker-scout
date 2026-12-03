"""Regressionstests Bughunt-Runde 8 — Fixgruppe D.

D-01: fehlgeschlagener ``research_save`` gilt nicht mehr als gespeichert.
D-02: eine Fundstelle braucht Mindestueberlappung mit der Teilfrage.
D-03: ein fehlgeschlagener Analyse-Write laesst die Session nicht aktiv.

Jeder Test ist ohne den zugehoerigen Fix rot (Rot-Beleg im Report).
"""

from __future__ import annotations

import json

import pytest

from scout.research import research_hooks as hooks
from scout.research.fetcher import Fetcher, Page, SearchHit
from scout.research.orchestrator import extract_findings, run_research
from scout.research.planner import build_plan

# ---------------------------------------------------------------------------
# D-01 — Save-Erfolg aus dem Result, nicht aus dem Op-Namen
# ---------------------------------------------------------------------------

FAILED_SAVES = [
    json.dumps({"status": "error", "message": "summary ist erforderlich",
                "error": "summary ist erforderlich"}),
    {"error": "summary ist erforderlich"},  # Legacy-Form ohne status
]

SUCCESSFUL_SAVES = [
    json.dumps({"status": "ok", "research_id": "r-1"}),
    {"status": "completed", "research_id": "r-1"},
    "{}",  # Host ohne verwertbares Result: Verhalten wie bisher (Erfolg)
]


@pytest.fixture()
def hook_env(tmp_path, monkeypatch):
    results = tmp_path / "results"
    plans = tmp_path / "plans"
    results.mkdir()
    plans.mkdir()
    monkeypatch.setattr(hooks, "RESULTS_DIR", results, raising=True)
    monkeypatch.setattr(hooks, "PLANS_DIR", plans, raising=True)
    monkeypatch.setattr(hooks, "TRACKER_PATH", tmp_path / "tracker.json", raising=True)
    saved = dict(hooks._tool_call_tracker)
    hooks._tool_call_tracker.clear()
    hooks._tool_call_tracker.update({
        "firecrawl_calls": [], "research_started": None, "research_saved": False,
    })
    try:
        yield results, plans
    finally:
        hooks._tool_call_tracker.clear()
        hooks._tool_call_tracker.update(saved)


def _write_plan(plans, rid: str) -> None:
    (plans / f"{rid}.json").write_text(json.dumps({
        "id": rid,
        "query": "HNSW gegen IVF",
        "depth": 2,
        "created_at": "2026-12-03T00:00:00+00:00",
    }), encoding="utf-8")


@pytest.mark.parametrize("result", FAILED_SAVES)
def test_failed_save_keeps_tracker_and_session_end_writes_partial(hook_env, result):
    results, plans = hook_env
    rid = "r8-fail"
    _write_plan(plans, rid)
    hooks._tool_call_tracker.update({"research_started": rid, "research_saved": False})

    hooks.on_post_tool_call(
        tool_name="research",
        args={"op": "save", "research_id": rid},
        result=result,
    )

    assert hooks._tool_call_tracker["research_saved"] is False, (
        "fehlgeschlagener Save darf nicht als gespeichert gelten"
    )

    hooks.on_session_end()

    result_path = results / f"{rid}.json"
    assert result_path.exists(), "partial-Sicherung fehlt nach fehlgeschlagenem Save"
    saved = json.loads(result_path.read_text(encoding="utf-8"))
    assert saved["status"] == "partial"
    assert saved["_auto_saved"] is True
    assert not (plans / f"{rid}.json").exists(), "Plan blieb nach der Sicherung liegen"


@pytest.mark.parametrize("result", SUCCESSFUL_SAVES)
def test_successful_save_marks_saved_and_skips_partial(hook_env, result, monkeypatch):
    monkeypatch.setattr("scout.shared.memory.memory_available", lambda: False)
    results, plans = hook_env
    rid = "r8-ok"
    _write_plan(plans, rid)
    hooks._tool_call_tracker.update({"research_started": rid, "research_saved": False})

    hooks.on_post_tool_call(
        tool_name="research",
        args={"op": "save", "research_id": rid},
        result=result,
    )

    assert hooks._tool_call_tracker["research_saved"] is True

    hooks.on_session_end()

    assert list(results.glob("*.json")) == [], "erfolgreicher Save erzeugte ein partial"
    assert (plans / f"{rid}.json").exists()


# ---------------------------------------------------------------------------
# D-02 — Mindestueberlappung fuer Fundstellen
# ---------------------------------------------------------------------------

QUERY = "Vergleich HNSW Index gegen IVF Speicherverbrauch"

# Nur "Speicherverbrauch" kommt beilaeufig vor — kein HNSW, kein IVF, kein Index.
NOISE = (
    "Der Speicherverbrauch einer Anwendung laesst sich mit Profilern messen. "
    "Diese Einfuehrung erklaert die Grundlagen der Messung im Betrieb und "
    "zeigt typische Fallstricke bei der Auswertung von Messreihen. "
) * 3


def _noise_page() -> Page:
    page = Page(url="https://blog.example/messwerkzeuge", status=200, content=NOISE)
    page.title = "Ein Blogartikel ueber Messwerkzeuge"
    return page


def test_terms_drops_comparison_fillers():
    from scout.research.orchestrator import _terms
    terms = _terms(QUERY)
    assert {"gegen", "vergleich"} & terms == set()
    assert {"hnsw", "index", "ivf", "speicherverbrauch"} <= terms


def test_min_overlap_is_absolute_not_ratio():
    """R8-15: Die Schwelle waechst NICHT mit der Frage — sie war der Totalausfall."""
    from scout.research.orchestrator import _min_overlap
    assert _min_overlap(set()) == 0
    assert _min_overlap({"hnsw"}) == 1            # Ein-Wort-Frage bleibt moeglich
    assert _min_overlap({"hnsw", "index"}) == 2
    assert _min_overlap({"hnsw", "index", "ivf", "speicherverbrauch"}) == 2
    assert _min_overlap({"a", "b", "c", "d", "e", "f"}) == 2


def test_incidental_single_term_is_not_a_finding():
    assert extract_findings(_noise_page(), QUERY) == []


def test_noise_page_keeps_gaps_and_runs_second_round():
    plan = build_plan(QUERY, depth=4, max_sources=4)
    page = _noise_page()

    def search_fn(query, limit=5):
        return [SearchHit(url=page.url, title=page.title or "", description="")]

    fetcher = Fetcher(search_fn=search_fn, scrape_fn=lambda url: page)
    outcome = run_research(QUERY, depth=4, max_sources=4, fetcher=fetcher, plan=plan)

    assert outcome.findings == [], "beilaeufiges Stichwort wurde als Fundstelle gewertet"
    assert outcome.gaps, "ohne echte Fundstelle muessen Luecken gemeldet werden"
    assert outcome.rounds_run == 2, "die Nachfass-Runde muss laufen"
    assert outcome.error


def test_real_coverage_still_yields_findings_and_no_gaps():
    body = (
        "Der HNSW Index verbraucht weniger Speicher als IVF bei gleicher "
        "Trefferqualitaet und skaliert besser mit der Anzahl der Vektoren. "
    ) * 6
    page = Page(url="https://example.org/hnsw-ivf", status=200, content=body)
    plan = build_plan(QUERY, depth=1, max_sources=4)
    fetcher = Fetcher(
        search_fn=lambda query, limit=5: [SearchHit(url=page.url, title="Vergleich")],
        scrape_fn=lambda url: page,
    )

    outcome = run_research(QUERY, depth=1, max_sources=4, fetcher=fetcher, plan=plan)

    assert outcome.findings
    assert outcome.gaps == []
    assert outcome.rounds_run == 1


# ---------------------------------------------------------------------------
# D-03 — Analyse-Session nach fehlgeschlagenem Write immer schliessen
# ---------------------------------------------------------------------------


class _Store:
    """Minimaler fts5-Store: erster Write kann scheitern, danach gesund."""

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls: list[dict] = []
        self.closed = 0

    def replace_origins(self, mapping):
        self.calls.append(json.loads(json.dumps(mapping)))
        if self.fail:
            raise OSError("database is locked")
        return {"added": 1, "removed": 0, "superseded": 0, "reactivated": 0}

    def stats(self):
        return {}

    def close(self):
        self.closed += 1


@pytest.fixture()
def analysis_session():
    from scout.analysis.analysis_session import _analysis_session as session

    session.reset()
    try:
        yield session
    finally:
        session.reset()


def test_failed_write_resets_session_and_later_turns_are_tracked(
    monkeypatch, analysis_session
):
    from scout.analysis.analysis_core import track_tool_call
    from scout.shared import memory

    session = analysis_session
    flaky = _Store(fail=True)
    monkeypatch.setattr(memory, "backend", lambda: "fts5")
    monkeypatch.setattr(memory, "_open_store", lambda read_only=False: flaky)

    session.start("code", "analysiere modul a")
    session.add_tool_call("code_symbols", "path=a.py", 10, "ok")
    session.add_tool_call("code_diagnostics", "path=a.py", 20, "ok")
    first_id = session.session_id

    memory.on_session_end()

    assert flaky.calls, "Store wurde nicht beschrieben"
    assert session.active is False, "Session blieb nach fehlgeschlagenem Write aktiv"
    assert session.session_id == ""

    # Turn 2 im selben Prozess: die naechste Analyse muss eine neue Session starten.
    track_tool_call(
        tool_name="analysis",
        args={"op": "deadcode", "path": "b.py"},
        result="{}",
        duration_ms=30,
        status="ok",
    )
    # Ein Tool, das ANALYSIS_TOOLS kennt, damit der Turn auch gezaehlt wird.
    track_tool_call(
        tool_name="code_lsp",
        args={"op": "references", "path": "b.py"},
        result="{}",
        duration_ms=5,
        status="ok",
    )

    assert session.active is True
    assert session.session_id and session.session_id != first_id
    assert session.intent == "deadcode"
    assert [t["name"] for t in session.tools_used] == ["code_lsp"]

    # Zweites Session-Ende mit gesundem Store: Turn 2 wird persistiert.
    healthy = _Store(fail=False)
    monkeypatch.setattr(memory, "_open_store", lambda read_only=False: healthy)
    second_id = session.session_id

    memory.on_session_end()

    payload = None
    for mapping in healthy.calls:
        for origin, docs in mapping.items():
            if origin == f"scout/analysis/{second_id}":
                payload = json.loads(docs[0]["content"])
    assert payload is not None, "Turn 2 wurde nicht persistiert"
    assert payload["analysis_id"] == second_id
    assert payload["intent"] == "deadcode"
    assert payload["tools_used"] == 1
    assert session.active is False
