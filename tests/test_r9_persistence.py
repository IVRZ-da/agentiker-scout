"""Runde 9, Welle 2 — Persistenz (R9-02, R9-03, R9-04, R9-13, R9-16, R9-17).

* R9-02 — die Session-Identitaet kam aus dem Dateiinhalt. Eine kopierte Datei
  ``A.json`` mit ``session_id: victim`` schrieb beim Speichern in die fremde
  Session und ueberschrieb dort Projekt und Findings.
* R9-03 — ``list_sessions`` sortierte nach Dateiname (uuid4), obwohl der
  Docstring "neueste zuerst" verspricht; ``history(limit=1)`` lieferte eine
  zufaellige Session.
* R9-04 — Custom-Pattern-Store ohne Lock und mit festem ``.tmp``: parallele
  Saves erzeugten ``FileNotFoundError`` und doppelte ``CUSTOM_001``.
* R9-13 — ``delete`` nahm den Session-Lock nicht; ein paralleler Save legte
  die geloeschte Datei wieder an.
* R9-16 — Kategorie-Index driftete bei Update und Delete (Geister-IDs).
* R9-17 — kaputte ``custom_patterns.json`` wurde ohne Backup ueberschrieben.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest

import scout.bughunt.core.patterns as _patterns_mod
import scout.bughunt.core.persistence as _persistence_mod
from scout.bughunt.core.patterns import (
    ALL_PATTERNS,
    PATTERNS_BY_CATEGORY,
    PATTERNS_BY_ID,
    delete_custom_pattern,
    get_pattern,
    get_patterns_by_category,
    init_patterns,
    save_custom_pattern,
)
from scout.bughunt.core.persistence import (
    _session_lock,
    delete_session,
    list_sessions,
    load_session,
    save_session,
)

# ── Fixtures ─────────────────────────────────────────────────────────


@pytest.fixture
def tmp_sessions(tmp_path):
    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    with patch.object(_persistence_mod, "SESSIONS_DIR", sessions_dir):
        yield sessions_dir


@pytest.fixture
def tmp_patterns(tmp_path):
    """Isolierter Custom-Pattern-Store mit frisch initialisiertem Index."""
    pat_dir = tmp_path / "patterns"
    pat_dir.mkdir()
    custom_file = pat_dir / "custom_patterns.json"

    saved = (dict(PATTERNS_BY_ID), {k: list(v) for k, v in PATTERNS_BY_CATEGORY.items()},
             list(ALL_PATTERNS))
    with patch.object(_patterns_mod, "PATTERNS_DIR", pat_dir), \
            patch.object(_patterns_mod, "SESSIONS_DIR", tmp_path / "sessions"), \
            patch.object(_patterns_mod, "CUSTOM_PATTERNS_FILE", custom_file):
        init_patterns()
        try:
            yield custom_file
        finally:
            PATTERNS_BY_ID.clear()
            PATTERNS_BY_ID.update(saved[0])
            PATTERNS_BY_CATEGORY.clear()
            PATTERNS_BY_CATEGORY.update({k: list(v) for k, v in saved[1].items()})
            ALL_PATTERNS.clear()
            ALL_PATTERNS.extend(saved[2])


def _save_payload(sid: str, project: str, finding: str | None = None) -> None:
    payload = {"session_id": sid, "project": project, "scope": "quick",
               "status": "open", "findings": [], "scan_count": 0,
               "started_at": "2026-01-01T00:00:00+00:00"}
    if finding:
        payload["findings"].append({"id": finding, "title": "x", "severity": "P3",
                                    "status": "open", "file": "a.py", "line": 1})
    _persistence_mod.SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    (Path(_persistence_mod.SESSIONS_DIR) / f"{sid}.json").write_text(
        json.dumps(payload), encoding="utf-8")


# ── R9-02: Identitaet ist der Dateiname ──────────────────────────────


class TestSessionIdentity:
    def test_load_uses_filename(self, tmp_sessions):
        _save_payload("A", "/proj/a")
        session = load_session("A")
        assert session is not None
        assert session.session_id == "A"

    def test_foreign_payload_id_is_ignored(self, tmp_sessions):
        _save_payload("A", "/proj/a")
        (tmp_sessions / "A.json").write_text(json.dumps({
            "session_id": "victim", "project": "/proj/a", "findings": [],
            "started_at": "2026-01-01T00:00:00+00:00",
        }), encoding="utf-8")
        session = load_session("A")
        assert session.session_id == "A"

    def test_save_does_not_write_into_foreign_session(self, tmp_sessions):
        _save_payload("victim", "/proj/victim")
        _save_payload("A", "/proj/a")
        (tmp_sessions / "A.json").write_text(json.dumps({
            "session_id": "victim", "project": "/proj/a", "findings": [],
            "started_at": "2026-01-01T00:00:00+00:00",
        }), encoding="utf-8")

        session = load_session("A")
        session.findings.append({"id": "f1", "title": "neu", "severity": "P2",
                                 "status": "open", "file": "a.py", "line": 1})
        save_session(session)

        victim = json.loads((tmp_sessions / "victim.json").read_text(encoding="utf-8"))
        assert victim["project"] == "/proj/victim"
        assert victim.get("findings") == []
        written = json.loads((tmp_sessions / "A.json").read_text(encoding="utf-8"))
        assert len(written["findings"]) == 1

    def test_list_uses_filename_not_payload(self, tmp_sessions):
        _save_payload("A", "/proj/a")
        (tmp_sessions / "A.json").write_text(json.dumps({
            "session_id": "victim", "project": "/proj/a", "findings": [],
            "started_at": "2026-01-01T00:00:00+00:00",
        }), encoding="utf-8")
        entries = list_sessions()
        assert [e["session_id"] for e in entries] == ["A"]


# ── R9-03: Sortierung nach Zeit ──────────────────────────────────────


class TestSessionOrder:
    def test_sorted_by_started_at_not_filename(self, tmp_sessions):
        _save_payload("zzz-old", "/proj/old")
        (tmp_sessions / "zzz-old.json").write_text(json.dumps({
            "session_id": "zzz-old", "project": "/proj/old", "findings": [],
            "started_at": "2020-01-01T00:00:00+00:00",
        }), encoding="utf-8")
        (tmp_sessions / "aaa-new.json").write_text(json.dumps({
            "session_id": "aaa-new", "project": "/proj/new", "findings": [],
            "started_at": "2026-12-04T12:00:00+00:00",
        }), encoding="utf-8")

        entries = list_sessions()
        assert [e["session_id"] for e in entries] == ["aaa-new", "zzz-old"]

    def test_missing_started_at_uses_mtime(self, tmp_sessions):
        old = tmp_sessions / "old.json"
        old.write_text(json.dumps({"project": "/p/old", "findings": []}), encoding="utf-8")
        os_time = time.time() - 86_400 * 30
        import os

        os.utime(old, (os_time, os_time))
        (tmp_sessions / "new.json").write_text(json.dumps({
            "project": "/p/new", "findings": [],
            "started_at": "2026-12-04T12:00:00+00:00",
        }), encoding="utf-8")

        entries = list_sessions()
        assert [e["session_id"] for e in entries] == ["new", "old"]


# ── R9-13: Delete unter dem Session-Lock ─────────────────────────────


class TestDeleteLocking:
    def test_delete_waits_for_writer(self, tmp_sessions):
        _save_payload("S", "/proj")
        result: dict = {}

        def _delete() -> None:
            result["value"] = delete_session("S")

        with _session_lock("S"):
            thread = threading.Thread(target=_delete)
            thread.start()
            thread.join(0.3)
            assert thread.is_alive(), "delete lief ohne den Lock zu respektieren"
            assert (tmp_sessions / "S.json").exists()

        thread.join(5)
        assert not thread.is_alive()
        assert result["value"] is True
        assert not (tmp_sessions / "S.json").exists()


# ── R9-04: parallele Saves ───────────────────────────────────────────


class TestParallelPatternSaves:
    def test_parallel_saves_get_unique_ids(self, tmp_patterns):
        errors: list[str] = []
        ids: list[str] = []
        lock = threading.Lock()

        def worker(n: int) -> None:
            try:
                pid = save_custom_pattern({
                    "name": f"Pattern {n}", "category": "other", "severity": "P2",
                    "description": f"d{n}", "scan_type": "grep",
                    "scan_query": f"QUERY_{n}", "scan_file_glob": "**/*.py",
                })
                with lock:
                    ids.append(pid)
            except Exception as exc:  # noqa: BLE001
                with lock:
                    errors.append(f"{type(exc).__name__}: {exc}")

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)

        assert errors == []
        assert len(ids) == 10
        assert len(set(ids)) == 10
        entries = json.loads(tmp_patterns.read_text(encoding="utf-8"))
        assert len(entries) == 10
        assert len({e["pattern_id"] for e in entries}) == 10

    def test_ids_continue_from_file_state(self, tmp_patterns):
        """Ein neuer Prozess (leerer Speicher) darf keine ID wiederverwenden."""
        first = save_custom_pattern({
            "name": "A", "category": "other", "severity": "P2", "description": "",
            "scan_type": "grep", "scan_query": "QA", "scan_file_glob": "**/*.py"})
        PATTERNS_BY_ID.clear()
        ALL_PATTERNS.clear()
        second = save_custom_pattern({
            "name": "B", "category": "other", "severity": "P2", "description": "",
            "scan_type": "grep", "scan_query": "QB", "scan_file_glob": "**/*.py"})
        assert first != second
        assert second == "CUSTOM_002"


# ── R9-16: Kategorie-Index ───────────────────────────────────────────


class TestCategoryIndex:
    def test_update_moves_pattern_between_categories(self, tmp_patterns):
        pid = save_custom_pattern({
            "name": "Umzug", "category": "security", "severity": "P2",
            "description": "", "scan_type": "grep", "scan_query": "QUMZUG",
            "scan_file_glob": "**/*.py"})
        assert any(p.pattern_id == pid for p in get_patterns_by_category("security"))

        again = save_custom_pattern({
            "name": "Umzug", "category": "performance", "severity": "P2",
            "description": "", "scan_type": "grep", "scan_query": "QUMZUG",
            "scan_file_glob": "**/*.py"})
        assert again == pid
        assert any(p.pattern_id == pid for p in get_patterns_by_category("performance"))
        assert not any(p.pattern_id == pid for p in get_patterns_by_category("security"))

    def test_delete_leaves_no_ghost_after_reinit(self, tmp_patterns):
        pid = save_custom_pattern({
            "name": "Weg", "category": "security", "severity": "P2",
            "description": "", "scan_type": "grep", "scan_query": "QWEG",
            "scan_file_glob": "**/*.py"})
        assert delete_custom_pattern(pid) is True
        init_patterns()
        assert get_pattern(pid) is None
        assert not any(p.pattern_id == pid
                       for patterns in PATTERNS_BY_CATEGORY.values()
                       for p in patterns)


# ── R9-17: kaputte Store-Datei ───────────────────────────────────────


class TestCorruptStore:
    def test_non_utf8_is_backed_up(self, tmp_patterns):
        tmp_patterns.write_bytes(b"\xff\xfe kein utf-8")
        pid = save_custom_pattern({
            "name": "Nach Crash", "category": "other", "severity": "P2",
            "description": "", "scan_type": "grep", "scan_query": "QCRASH",
            "scan_file_glob": "**/*.py"})
        assert pid == "CUSTOM_001"
        assert tmp_patterns.exists()  # R15-33: zeitgestempelte Backups

    def test_non_array_json_is_backed_up(self, tmp_patterns):
        tmp_patterns.write_text(json.dumps({"kaputt": True}), encoding="utf-8")
        pid = save_custom_pattern({
            "name": "Nach Objekt", "category": "other", "severity": "P2",
            "description": "", "scan_type": "grep", "scan_query": "QOBJ",
            "scan_file_glob": "**/*.py"})
        assert pid == "CUSTOM_001"
        # R15-33: Backupname zeitgestempelt
        backups = list(tmp_patterns.parent.glob("custom_patterns.json.*.bak"))
        assert backups
        assert json.loads(backups[0].read_text(encoding="utf-8")) == {"kaputt": True}
