"""Regressionen aus Bug-Hunt Runde 21 (scout 0.6.61 → 0.6.62).

Jeder Test nennt die Befund-ID aus ``skills/references/bughunt-runde21-report.md``.
"""
from __future__ import annotations

import json
import os
import time

import pytest

from scout.research.fetcher import MAX_BODY_BYTES, _read_body
from scout.shared.regex_scan import regex_batch


def test_r21_c1_redos_wird_erkannt_lineares_bleibt_nutzbar(tmp_path):
    """R21-C1: ``(a+)+$`` lief 96 s bei ``timeout=1``.

    Die Kanarie prueft jetzt gestaffelt und mit einem feindlichen zweiten Text
    (``'a'*n + 'b'``) — ``(a+)+$`` matcht auf ``'a'*n`` sofort und backtrackt
    erst am 'b'. Erwartet: Millisekunden statt Sekunden, Status
    ``slow_pattern`` statt eines leeren Dicts. Ein lineares Muster darf die
    schaerfere Probe nicht verlieren.
    """
    target = tmp_path / "t.txt"
    target.write_text("a" * 24 + "b\n", encoding="utf-8")
    status: dict[str, str] = {}
    started = time.monotonic()
    result = regex_batch([{"pattern_id": "p1", "scan_query": "(a+)+$"}],
                         str(tmp_path), timeout=1.0, status=status)
    elapsed = time.monotonic() - started

    assert elapsed < 5.0, f"Laufzeit {elapsed:.2f}s — die Frist greift nicht"
    assert status.get("p1") == "slow_pattern", status
    assert result["p1"] == []

    # Gegenprobe: ein lineares Muster laeuft die Staffel durch und findet.
    linear = tmp_path / "code.py"
    linear.write_text("wert = eval(eingabe)\n", encoding="utf-8")
    linear_status: dict[str, str] = {}
    linear_result = regex_batch([{"pattern_id": "p2", "scan_query": r"eval\("}],
                                str(tmp_path), timeout=5.0, status=linear_status)
    assert linear_status.get("p2") != "slow_pattern", linear_status
    assert linear_result["p2"], "lineares Muster lieferte keinen Treffer"


class _ChunkedResponse:
    """Minimalbild einer HTTP-Antwort: liefert ``read(n)`` stueckweise."""

    def __init__(self, total: int, per_read_delay: float = 0.0):
        self.remaining = total
        self.per_read_delay = per_read_delay

    def read(self, n: int = -1) -> bytes:
        if self.per_read_delay:
            time.sleep(self.per_read_delay)
        take = self.remaining if n < 0 else min(n, self.remaining)
        self.remaining -= take
        return b"x" * take

    # Der echte Pfad nutzt read1 (kehrt zurueck, sobald etwas da ist); ohne
    # diese Methode pruefte der Test nur den Fallback.
    read1 = read


def test_r21_c2_body_ueber_limit_wird_abgebrochen():
    """R21-C2: ein 40-MB-Body kostete 330 MB RSS.

    ``response.read()`` holte alles auf einmal; jetzt wird in Stuecken gelesen
    und bei ``MAX_BODY_BYTES`` abgebrochen, ohne den Body zu behalten.
    """
    response = _ChunkedResponse(MAX_BODY_BYTES + 65_536)
    raw, reason = _read_body(response, time.monotonic() + 30.0)

    assert reason == "body_too_large", reason
    assert raw == b""


def test_r21_c3_budget_deckelt_die_leseschleife():
    """R21-C3: ein Troepfel-Server lief 34,3 s bei einem Budget von 2 s.

    Der Socket-Timeout deckte nur einen einzelnen Read. Die Leseschleife
    prueft die Gesamtfrist vor jedem Stueck — hier liefert jeder Read 5 ms
    spaeter 64 KiB, die Frist ist nach 50 ms erreicht.
    """
    response = _ChunkedResponse(50_000_000, per_read_delay=0.005)
    started = time.monotonic()
    raw, reason = _read_body(response, time.monotonic() + 0.05)
    elapsed = time.monotonic() - started

    assert reason == "body_timeout", reason
    assert raw == b""
    assert elapsed < 1.0, f"Leseschleife lief {elapsed:.2f}s ueber die Frist"


def test_r21_b1_format_wird_nicht_immer_injiziert(monkeypatch):
    """R21-B1: ``_run_tool`` setzte unbedingt ``format=json``.

    Der analysis-Dispatcher bewirbt ``format`` nur fuer architecture/diff/ui_gap
    und weist es fuer ``risk`` ab — ``bug_hunt_stats`` bekam darum nie einen
    Risk-Score, sondern immer einen ``risk_error``.
    """
    from scout.analysis.tools import base
    from scout.shared import registry as registry_mod

    calls: list[dict] = []

    def fake_dispatch(name, args):
        calls.append(dict(args))
        return {"status": "ok", "risk_score": 0.0, "risk_level": "low"}

    monkeypatch.setattr(registry_mod.registry, "dispatch", fake_dispatch)

    base._run_tool("analysis", inject_format=False, op="risk", path="/tmp")
    assert calls[0] == {"op": "risk", "path": "/tmp"}, calls[0]

    # Gegenprobe: fuer code_intel bleibt die Injektion.
    base._run_tool("code_search", op="symbols", path="/tmp")
    assert calls[1].get("format") == "json", calls[1]


def test_r21_b3_triage_kuerzt_ueberlange_finding_ids(monkeypatch):
    """R21-B3: eine 100k-ID machte die triage-Antwort 200 222 Byte lang.

    ``verify``/``fix`` kuerzten denselben Fall ueber ``short_arg`` auf 277 Byte.
    """
    from scout.bughunt.tools import session as S

    class FakeSession:
        findings = [{"id": "abc12345", "status": "open"}]

        def update_finding(self, fid, updates):
            return fid == "abc12345"

    real_core = S.base._get_core()
    monkeypatch.setattr(real_core, "save_session", lambda session: None)
    monkeypatch.setattr(S, "_load_session", lambda core, sid: (FakeSession(), ""))

    out = S.bug_hunt_triage({
        "session_id": "s1",
        "finding_ids": ["abc12345", "Z" * 100_000],
        "status": "triaged",
    })

    assert len(out) < 2_000, f"Antwort {len(out)} Byte — IDs nicht gekuerzt"
    assert "Z" * 1_000 not in out
    assert "abc12345" in out


def test_r21_b4_frameworks_filter_applied_ist_nicht_invertiert():
    """R21-B4: ``applied`` wurde ueber die Nachfilter-Menge gerechnet.

    Gemessen: ``frameworks=[]`` meldete ``applied=true`` (nichts gefiltert),
    ``['php']`` meldete ``false``, obwohl 33 von 67 Patterns wegfielen.
    """
    from pathlib import Path

    from scout.bughunt.tools import scan as SC

    core = SC.base._get_core()
    root = str(Path(__file__).resolve().parents[2])

    resolved, _fw, _profile, stats = SC._resolve_scan_patterns(
        [], "all", ["php"], core, root)
    assert stats["candidates"] > stats["dropped"] > 0, stats
    assert len(resolved) == stats["candidates"] - stats["dropped"]

    # Gegenprobe: ohne Framework-Auswahl filtert nichts.
    _resolved, _fw2, _profile2, stats_all = SC._resolve_scan_patterns(
        [], "all", [], core, root)
    assert stats_all["dropped"] == 0, stats_all


class _OsProxy:
    """Reicht alles an ``os`` weiter, nur ``open`` ist im Test ersetzt."""

    def __init__(self, open_impl):
        self._open = open_impl

    def __getattr__(self, name):
        return getattr(os, name)

    def open(self, *args, **kwargs):
        return self._open(*args, **kwargs)


def test_r21_a1_retry_schliesst_keinen_fremden_fd(monkeypatch, tmp_path):
    """R21-A1: nach ``close`` fehlte der Sentinel.

    Scheitert der Reopen mit EMFILE, schloss ``finally`` die alte Nummer — die
    in einem Prozess mit Threads laengst neu vergeben sein kann (gemessen:
    'fd 3 nach dem Fehlerpfad: GESCHLOSSEN -> Bad file descriptor').
    """
    from scout.bughunt.core import persistence as P

    monkeypatch.setattr(P, "SESSIONS_DIR", tmp_path)
    monkeypatch.setattr(P, "_lock_belongs_to_path", lambda fd, path: False)

    calls = {"n": 0}
    decoys: list[int] = []

    def fake_open(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return os.open(*args, **kwargs)
        # Die Nummer des eben geschlossenen Lock-fd ist frei — hier belegt sie
        # ein fremder Deskriptor. Danach scheitert der Reopen.
        decoys.append(os.open(os.devnull, os.O_RDONLY))
        raise OSError(24, "Too many open files")

    monkeypatch.setattr(P, "os", _OsProxy(fake_open))

    with pytest.raises(OSError):
        with P._session_lock("r21a1", timeout=0.2):
            pass

    assert decoys, "der Fehlerpfad wurde nicht erreicht"
    os.fstat(decoys[0])  # wirft OSError, wenn finally den fremden fd geschlossen hat
    os.close(decoys[0])


def test_r21_a2_cleanup_zaehlt_nur_sessions(monkeypatch, tmp_path):
    """R21-A2: der Rueckgabewert zaehlte Temp-Reste als geloeschte Sessions.

    3 alte Sessions + 2 verwaiste Temp-Reste ergaben 5.
    """
    from scout.bughunt.core import persistence as P

    monkeypatch.setattr(P, "SESSIONS_DIR", tmp_path)
    old = time.time() - 30 * 86400
    for i in range(3):
        f = tmp_path / f"s{i}.json"
        f.write_text("{}", encoding="utf-8")
        os.utime(f, (old, old))
    for i in range(2):
        f = tmp_path / f".rest{i}.tmp"
        f.write_text("{}", encoding="utf-8")
        os.utime(f, (time.time() - 7200, time.time() - 7200))

    assert P.cleanup_old_sessions(max_sessions=999, max_age_days=7) == 3
    assert not list(tmp_path.glob(".*.tmp")), "Temp-Reste blieben liegen"


def test_r21_a3_dedupe_ohne_fundstelle_ist_linear():
    """R21-A3: fundstellenlose Findings liefen alle in einen Bucket.

    2000 von ihnen kosteten 1 999 000 ``is_same_finding``-Aufrufe (1,97 s),
    die laut model.py:105 immer False liefern.
    """
    from scout.bughunt.core import persistence as P

    new = [{"title": f"t{i}", "line": i % 7, "severity": "P3",
            "status": "open", "pattern_id": ""} for i in range(2000)]
    started = time.monotonic()
    out = P._dedupe_incoming(new)
    elapsed = time.monotonic() - started

    assert len(out) == 2000, "fundstellenlose Eintraege duerfen nicht verschwinden"
    assert elapsed < 0.5, f"{elapsed:.2f}s — der Bucket degeneriert weiter"

    # Gegenprobe: mit Fundstelle wird weiterhin dedupliziert.
    dup = [{"title": "x", "file": "a.py", "line": 1, "pattern_id": "",
            "status": "open", "updated_at": "2026-01-01"} for _ in range(3)]
    assert len(P._dedupe_incoming(dup)) == 1


def test_r21_a5_nan_in_tiefer_struktur_wird_bereinigt():
    """R21-A5: die Rekursion brach bei Tiefe 32 ab und gab den Rest unveraendert.

    Ein NaN darunter ueberlebte, ``clean != data`` schlug nicht an, und jeder
    Save scheiterte danach ohne Hinweis an ``allow_nan=False``.
    """
    from scout.bughunt.core import persistence as P

    depth = 40
    node: dict = {"v": float("nan")}
    for _ in range(depth):
        node = {"n": node}

    clean = P._sanitize_nonfinite(node)

    cursor = clean
    for _ in range(depth):
        cursor = cursor["n"]
    assert cursor["v"] is None, "NaN in Tiefe 41 ueberlebte die Bereinigung"
    assert clean != node


def test_r21_a4_tiefe_verschachtelung_liefert_envelope(monkeypatch, tmp_path):
    """R21-A4: ``json.loads`` warf RecursionError aus dem Handler heraus.

    ``list``/``stats``/``report`` brachen mit einem Stacktrace ab, statt das
    Envelope 'Session ... unlesbar' zu liefern — der Vertrag 'ein Handler wirft
    nie' war gebrochen.
    """
    from scout.bughunt.core import persistence as P

    monkeypatch.setattr(P, "SESSIONS_DIR", tmp_path)
    target = tmp_path / "deep0001.json"
    target.write_text("[" * 20_000 + "]" * 20_000, encoding="utf-8")

    payload, reason = P._read_payload_with_reason(target)

    assert payload is None
    assert "zu tief" in reason, reason


def _filter_session():
    from scout.bughunt.core.model import BugHuntSession

    session = BugHuntSession(project="/test")
    session.findings = [
        {"id": "aaa11111", "title": "offen", "severity": "P2",
         "category": "security", "status": "open", "file": "x.py", "line": 1},
        {"id": "bbb22222", "title": "info", "severity": "INFO",
         "category": "code-quality", "status": "fixed", "file": "y.py", "line": 2},
    ]
    return session


def test_r21_b2_category_filter_ist_case_insensitiv():
    """R21-B2: ``category='Security'`` bestand die Validierung und lieferte 0."""
    session = _filter_session()
    assert len(session.get_findings(category="Security")) == 1
    assert len(session.get_findings(category="security")) == 1


def test_r21_b6_p4_filter_findet_info_findings():
    """R21-B6: das Schema bewirbt ``P4``, gespeichert wird ``INFO``."""
    session = _filter_session()
    treffer = session.get_findings(severity="P4")
    assert len(treffer) == 1 and treffer[0]["id"] == "bbb22222"


def test_r21_b7_status_all_und_closed_funktionieren():
    """R21-B7: ``all``/``closed`` standen im Fehlertext, waren aber nicht implementiert."""
    session = _filter_session()
    assert len(session.get_findings(status="all")) == 2
    assert len(session.get_findings(status="closed")) == 1
    assert len(session.get_findings(status="OPEN")) == 1


def test_r21_b5_history_meldet_fehlende_timeline(monkeypatch, tmp_path):
    """R21-B5: ohne Anbieter fehlte der Schluessel still.

    ``analysis_timeline`` ist in keinem Schema; die Antwort sah vollstaendig aus.
    """
    from types import SimpleNamespace

    from scout.bughunt.tools import history as H

    monkeypatch.setattr(
        H.base, "_get_core",
        lambda: SimpleNamespace(list_sessions=lambda **kwargs: []))

    out = json.loads(H.bug_hunt_history({"path": str(tmp_path)}))

    assert "timeline" not in out
    assert "kein Timeline-Anbieter" in out.get("timeline_error", ""), out


class _DeadFetcher:
    """Jeder Scrape scheitert — der Netzausfall-Fall."""

    last_error = "timeout"

    def scrape(self, url):
        from scout.research.fetcher import Page

        return Page(url=url, error="timeout", status=0)


def test_r21_c4_netzausfall_ist_nicht_leere_ausbeute(monkeypatch):
    """R21-C4: bei ``pages_read 0``/``pages_failed 3`` meldete der Lauf
    'Seiten gelesen, aber keine relevante Fundstelle extrahiert'."""
    from scout.research import orchestrator as O
    from scout.research.fetcher import SearchHit
    from scout.research.planner import ResearchPlan

    plan = ResearchPlan(query="Postgres Index Tuning", depth=1, max_sources=5,
                        sub_queries=["q"], rounds=1, per_query_limit=5)
    hits = [SearchHit(url=f"http://127.0.0.1/{i}") for i in range(3)]
    monkeypatch.setattr(O, "_search_round", lambda *a, **k: hits)

    out = O.run_research("Postgres Index Tuning", depth=1, max_sources=5,
                         fetcher=_DeadFetcher(), plan=plan)

    assert "keine Seite lesbar" in (out.error or ""), out.error
    assert "timeout" in (out.error or ""), out.error


def test_r21_c5_kappung_gegen_den_plan(monkeypatch):
    """R21-C5: ``max_sources=1000`` las 60 Seiten, ``plan.max_sources`` ist 50."""
    from scout.research import orchestrator as O
    from scout.research.fetcher import Page, SearchHit
    from scout.research.planner import ResearchPlan

    plan = ResearchPlan(query="Postgres Index Tuning", depth=1, max_sources=50,
                        sub_queries=["q"], rounds=1, per_query_limit=60)
    hits = [SearchHit(url=f"http://127.0.0.1/{i}") for i in range(60)]
    text = "Postgres Index Tuning mit Messung statt Bauchgefuehl. " * 10

    class _GoodFetcher:
        last_error = ""

        def scrape(self, url):
            return Page(url=url, title="t", content=text, status=200)

    monkeypatch.setattr(O, "_search_round", lambda *a, **k: hits)

    out = O.run_research("Postgres Index Tuning", depth=1, max_sources=1000,
                         fetcher=_GoodFetcher(), plan=plan)

    assert len(out.sources) == 50, len(out.sources)
    assert out.sources_truncated == 10, out.sources_truncated


def test_r21_c6_split_findings_trennt_funde_und_fehler():
    """R21-C6: ``error`` gewann immer — Funde waren weg, ``partial`` unerreichbar."""
    from scout.analysis.tools.perf_sec import _split_findings

    # Funde UND Fehler im selben Dict: beides bleibt erhalten.
    items, errs = _split_findings({"findings": [{"file": "a"}], "error": "x"})
    assert len(items) == 1 and len(errs) == 1

    # "errors" ist ein Fundstellen-Container (D-10) — error-Eintraege werden
    # daraus abgespalten, reine Fundstellen bleiben Funde.
    items, errs = _split_findings({"errors": [{"file": "a"}, {"error": "boom"}]})
    assert len(items) == 1 and len(errs) == 1

    # Error-Dicts in einer Liste zaehlen nicht mehr als Fund.
    items, errs = _split_findings([{"error": "boom"}, {"file": "a"}])
    assert len(items) == 1 and len(errs) == 1
