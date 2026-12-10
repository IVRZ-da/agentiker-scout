"""Regressionen Runde 20 — Fixwelle 0.6.60 (A1, A2, A4, A7, C6, C7).

Jeder Test bildet den Befund aus ``skills/references/bughunt-runde20-report.md``
nach: ohne den Fix muss er rot sein.

Session-Dateien werden — wie in der Hunt-Sonde — direkt als JSON geschrieben;
``save_session`` erwartet ein ``BugHuntSession``-Objekt, das ``load_session``
liefert.
"""

from __future__ import annotations

import json
import os
import time

import pytest

from scout.bughunt.core import persistence as P


@pytest.fixture()
def store(tmp_path, monkeypatch):
    """Isolierter Session-Store (kein Zugriff auf den Live-Bestand)."""
    monkeypatch.setattr(P, "SESSIONS_DIR", tmp_path)
    from scout.bughunt import bughunt_core as C

    if hasattr(C, "SESSIONS_DIR"):
        monkeypatch.setattr(C, "SESSIONS_DIR", tmp_path)
    return tmp_path


def _write(store, sid: str, findings=None, **extra) -> "object":
    data = {"session_id": sid, "project": "/tmp/x", "status": "open",
            "findings": findings or [], "scan_count": 0}
    data.update(extra)
    path = store / f"{sid}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _age(path, days: float = 40.0) -> None:
    old = time.time() - days * 86400
    os.utime(path, (old, old))


# --- A1: Cleanup wartet nicht auf einen gehaltenen Lock -------------------

def test_cleanup_does_not_wait_for_held_lock(store):
    sid = "held000aaaaa"
    path = _write(store, sid)
    _age(path)

    started = time.monotonic()
    with P._session_lock(sid):  # haelt den Lock (eigener OFD)
        deleted = P.cleanup_old_sessions(max_sessions=1000, max_age_days=30)
    elapsed = time.monotonic() - started

    assert deleted == 0, "belegte Session darf nicht geloescht werden"
    assert elapsed < 2.0, f"Cleanup blockierte {elapsed:.2f}s auf einem Lock"
    assert path.exists()


# --- A7: Kandidatur wird nach dem Lock erneut geprueft --------------------

def test_cleanup_skips_rewritten_session(store):
    sid = "rewr000bbbbb"
    path = _write(store, sid)
    _age(path)
    stale_mtime = P._stat_mtime(path)

    # paralleler Writer: frischer Inhalt + frische mtime
    path.write_text(json.dumps({"session_id": sid, "project": "/tmp/x",
                                "status": "open", "findings": [],
                                "scan_count": 1}), encoding="utf-8")

    assert P._remove_session_file(path, stale_mtime) is False
    assert path.exists(), "frisch geschriebene Session wurde geloescht"


# --- A2: nicht-skalare Werte im Dedupe-Bucket -----------------------------

def test_dedupe_accepts_unhashable_values(store):
    base = {"pattern_id": None, "title": "t", "severity": "P2", "status": "open"}
    a = dict(base, id="a1", file=["x.py"], line=[1])
    b = dict(base, id="a2", file=["x.py"], line=[1])

    merged = P._dedupe_incoming([a, b])

    assert len(merged) == 1, "gleiche Werte muessen verschmelzen"
    assert P._bucket_value([1, 2]) == P._bucket_value([1, 2])
    assert P._bucket_value("x.py") != P._bucket_value(["x.py"])


def test_save_session_survives_list_file(store):
    sid = "list000cccc"
    path = _write(store, sid, findings=[
        {"id": "f1", "file": ["x.py"], "line": [1], "title": "t",
         "severity": "P2", "status": "open"},
    ])

    sess = P.load_session(sid)
    assert sess is not None
    P.save_session(sess)  # darf keinen TypeError werfen
    assert path.exists()


# --- A4: NaN aus Altbestand wird beim Laden saniert -----------------------

def test_nan_is_sanitized_on_load(store):
    sid = "nan000ddddddd"
    path = store / f"{sid}.json"
    path.write_text(
        '{"session_id": "%s", "project": "/tmp/x", "status": "open", '
        '"scan_count": 0, "findings": [{"id": "f", "line": NaN, '
        '"title": "t", "severity": "P2", "status": "open"}]}' % sid,
        encoding="utf-8",
    )

    sess = P.load_session(sid)
    assert sess is not None
    P.save_session(sess)  # ohne Fix: ValueError "Out of range float values"
    assert "NaN" not in path.read_text(encoding="utf-8")


# --- C6: Fehler-Dict der Sicherheitssektion ist kein "ok" -----------------

def test_security_timeout_is_not_ok(monkeypatch, tmp_path):
    import scout.shared.registry as reg_mod
    from scout.analysis.tools import base as B
    from scout.analysis.tools import perf_sec as PS

    class _NoHost:
        def dispatch(self, name, args=None, **kwargs):
            return None

        def get_entry(self, name):
            return None

    monkeypatch.setattr(reg_mod, "registry", _NoHost())
    monkeypatch.setattr(reg_mod, "hermes_has_tool", lambda name: False)
    monkeypatch.setattr(
        B, "_run_shared_pattern_scans",
        lambda path, kinds=None, scan_language="", timeout=None: {
            "pattern_matches": [], "patterns_scanned": 0})
    monkeypatch.setattr(
        PS, "_call_tool",
        lambda name, timeout=120, **kw: {
            "error": f"timeout after {timeout}s", "tool": name})

    (tmp_path / "m.py").write_text("x = 1\n", encoding="utf-8")
    result = json.loads(PS.analysis_security_tool(
        {"path": str(tmp_path), "kinds": ["all"], "persist": False}))

    assert result["status"] != "ok", (
        "Sicherheits-Timeout darf nicht als ok gemeldet werden: %r"
        % (result.get("status"),))
    assert result.get("degraded") is True


# --- C7: "skipped" ist kein Erfolg ---------------------------------------

def test_skipped_section_is_not_a_failure():
    """R20-C7: bewusst NICHT als Ausfall gezaehlt (Befund nach Pruefung verworfen).

    "skipped" heisst "nicht angefordert" (z.B. kinds ohne ``error``-Parameter).
    Als Ausfall gezaehlt kippte ein sonst sauberer Lauf auf ``status: error``
    — siehe tests/test_analysis/test_coverage_perf_sec_paths.py.
    """
    from scout.analysis.tools.base import _section_failed

    assert _section_failed({"status": "skipped"}) is False
    assert _section_failed({"status": "error"}) is True
    assert _section_failed({"status": "partial"}) is False


# --- B1: Filter muessen Text sein ---------------------------------------

def test_list_rejects_non_string_filters(store):
    from scout.bughunt.tools import session as S

    sid = json.loads(S.bug_hunt_start(
        {"project": "/tmp/x", "scope": "quick"}))["session_id"]

    bad = json.loads(S.bug_hunt_list({"session_id": sid, "severity": 5}))
    assert bad["status"] == "error"
    assert "severity" in bad["error"]

    assert json.loads(S.bug_hunt_list(
        {"session_id": sid, "status": 5}))["status"] == "error"
    # Sammelfilter bleiben erlaubt
    assert json.loads(S.bug_hunt_list(
        {"session_id": sid, "status": "closed"}))["status"] == "ok"


# --- B3: Zeile wird normalisiert ----------------------------------------

def test_finding_line_is_normalized(store):
    from scout.bughunt.tools import session as S

    sid = json.loads(S.bug_hunt_start(
        {"project": "/tmp/x", "scope": "quick"}))["session_id"]
    first = json.loads(S.bug_hunt_finding({
        "session_id": sid, "title": "dup", "severity": "P3",
        "file": "a.py", "line": "3"}))
    second = json.loads(S.bug_hunt_finding({
        "session_id": sid, "title": "dup", "severity": "P3",
        "file": "a.py", "line": 3}))

    assert first["created"] is True
    assert second["created"] is False, '"3" und 3 sind dieselbe Zeile'
    assert json.loads(S.bug_hunt_stats(
        {"session_id": sid}))["total"] == 1


# --- B5: unbekanntes Pattern kostet keinen Zaehlwalk --------------------

def test_unknown_pattern_skips_tree_walk(store, monkeypatch, tmp_path):
    from scout.bughunt.tools import scan as SCAN

    calls = []
    monkeypatch.setattr(
        SCAN, "_tree_too_large",
        lambda *a, **kw: calls.append(a) or (False, 0))

    result = json.loads(SCAN.bug_hunt_scan({
        "patterns": ["GIBT_ES_NICHT"], "path": str(tmp_path)}))

    assert result["status"] == "error"
    assert calls == [], "Zaehlwalk lief vor der Pattern-Validierung"


# --- R20-01: stats ruft den analysis-Dispatcher -------------------------

def test_stats_calls_analysis_dispatcher(store, monkeypatch):
    from scout.bughunt.tools import base as B
    from scout.bughunt.tools import session as S

    seen = []

    def fake_call_tool(name, **kwargs):
        seen.append((name, kwargs))
        return {"risk_score": 7}

    monkeypatch.setattr(B, "_call_tool", fake_call_tool)
    sid = json.loads(S.bug_hunt_start(
        {"project": "/tmp/x", "scope": "quick"}))["session_id"]
    result = json.loads(S.bug_hunt_stats({"session_id": sid}))

    assert ("analysis", {"inject_format": False, "op": "risk", "path": "/tmp/x"}) in seen, seen
    assert result.get("risk_score") == 7
    assert "risk_error" not in result

# --- Runde 20, P3-Welle (0.6.61) ----------------------------------------

def test_frameworks_filter_reports_not_applied(store, tmp_path):
    """R21-B4: ``applied`` sagt, ob der Filter Patterns entfernt hat.

    S010 traegt kein php-Tag, also filtert der Filter hier nichts — die
    R20-Fassung rechnete ueber die Nachfilter-Menge und war invertiert.
    """
    from scout.bughunt.tools import scan as SCAN
    from scout.bughunt.tools import session as S

    sid = json.loads(S.bug_hunt_start(
        {"project": str(tmp_path), "scope": "quick"}))["session_id"]
    (tmp_path / "m.py").write_text("x = 1\n", encoding="utf-8")
    result = json.loads(SCAN.bug_hunt_scan({
        "session_id": sid, "patterns": ["S010"], "frameworks": ["php"],
        "path": str(tmp_path)}))

    filt = result.get("frameworks_filter") or {}
    assert filt.get("frameworks") == ["php"]
    assert filt.get("applied") is False


def test_scan_reports_max_files_checked(store, tmp_path):
    """R20-B8: der Schluessel existiert jetzt auch im Normalfall (True)."""
    from scout.bughunt.tools import scan as SCAN
    from scout.bughunt.tools import session as S

    sid = json.loads(S.bug_hunt_start(
        {"project": str(tmp_path), "scope": "quick"}))["session_id"]
    (tmp_path / "m.py").write_text("x = 1\n", encoding="utf-8")
    result = json.loads(SCAN.bug_hunt_scan({
        "session_id": sid, "patterns": ["S010"], "path": str(tmp_path)}))

    assert result["max_files_checked"] is True


def test_export_rejects_non_string_output(store):
    """R20-B7: output=5 schrieb still eine Datei namens "5"."""
    from scout.bughunt.tools import session as S

    sid = json.loads(S.bug_hunt_start(
        {"project": "/tmp/x", "scope": "quick"}))["session_id"]
    result = json.loads(S.bug_hunt_export({
        "session_id": sid, "format": "json", "output": 5}))

    assert result["status"] == "error"
    assert "output" in result["error"]


def test_call_tool_passes_timeout_as_tool_argument(monkeypatch):
    """R20-C1: ``timeout=`` ist ein Tool-Argument, der Watchdog heisst anders."""
    from scout.analysis.tools import base as B

    seen = {}
    monkeypatch.setattr(B, "_run_tool",
                        lambda name, inject_format=True, **kw: seen.update(kw) or {"ok": True})

    B._call_tool("irgendein_tool", timeout=5)

    assert seen.get("timeout") == 5, "timeout muss beim Tool ankommen"
