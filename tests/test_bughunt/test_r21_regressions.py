"""Regressionen aus Bug-Hunt Runde 21 (scout 0.6.61 → 0.6.62).

Jeder Test nennt die Befund-ID aus ``skills/references/bughunt-runde21-report.md``.
"""
from __future__ import annotations

import time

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
