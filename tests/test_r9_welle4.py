"""R9 Welle 4 — Regressionstests fuer die Befunde R9-14 … R9-40.

Jeder Test nennt den Befund, den er festhaelt. Die Datei deckt bewusst nur
das *neue* Verhalten ab; die Altvertraege stehen in den bestehenden Dateien.
"""

from __future__ import annotations

import json

import pytest


def _close_open_sessions() -> None:
    """Testverzeichnis aufraeumen: nur eine offene Session je Test."""
    from scout.bughunt import bughunt_core as core

    for entry in core.list_sessions():
        sid = entry.get("session_id") if isinstance(entry, dict) else None
        if not sid:
            continue
        session = core.load_session(sid)
        if session is not None and str(getattr(session, "status", "open")) == "open":
            session.close()
            core.save_session(session)


# ======================================================================
# R9-40 / R9-32: Kontext-Banner
# ======================================================================


class TestSessionContextDiskDriven:
    def test_closed_sessions_are_not_listed(self, tmp_path):
        from scout.bughunt import bughunt_core as core
        from scout.bughunt.bughunt_hooks import _hook_cache, session_context

        _hook_cache.clear()
        _close_open_sessions()
        closed = core.BugHuntSession(project="/geschlossen")
        closed.close("fertig")
        core.save_session(closed)
        open_session = core.BugHuntSession(project="/offen")
        core.save_session(open_session)

        text = session_context()
        assert open_session.session_id in text
        assert closed.session_id not in text
        assert "Aktive Session" in text

    def test_recommendation_names_the_session_id(self):
        from scout.bughunt import bughunt_core as core
        from scout.bughunt.bughunt_hooks import _hook_cache, session_context

        _hook_cache.clear()
        _close_open_sessions()
        session = core.BugHuntSession(project="/nur-eine")
        core.save_session(session)
        text = session_context()
        assert f'session_id="{session.session_id}"' in text
        # Die alten Kurznamen sind gefallen (R9-32).
        assert "bug_hunt_list()" not in text


# ======================================================================
# R9-28: keine Findings in geschlossene Sessions
# ======================================================================


class TestFindingIntoClosedSession:
    def test_closed_session_is_rejected(self):
        from scout.bughunt import bughunt_core as core
        from scout.bughunt.tools.session import bug_hunt_finding

        session = core.BugHuntSession(project="/x")
        session.close("zu")
        core.save_session(session)

        result = json.loads(bug_hunt_finding({
            "session_id": session.session_id, "title": "spaet", "severity": "P2"}))
        assert result["status"] == "error"
        assert "geschlossen" in result["error"]

    def test_open_session_still_accepts(self):
        from scout.bughunt import bughunt_core as core
        from scout.bughunt.tools.session import bug_hunt_finding

        session = core.BugHuntSession(project="/y")
        core.save_session(session)
        result = json.loads(bug_hunt_finding({
            "session_id": session.session_id, "title": "rechtzeitig", "severity": "P3"}))
        assert result.get("error") is None
        assert result["created"] is True


# ======================================================================
# R9-33: triage mit unbekannten IDs
# ======================================================================


class TestTriageUnknownIds:
    def _session_with_finding(self):
        from scout.bughunt import bughunt_core as core

        session = core.BugHuntSession(project="/t")
        finding_id = session.add_finding(core.Finding(title="Fund", severity="P2"))
        core.save_session(session)
        return session, finding_id

    def test_all_ids_unknown_is_an_error(self):
        from scout.bughunt.tools.session import bug_hunt_triage

        session, _ = self._session_with_finding()
        result = json.loads(bug_hunt_triage({
            "session_id": session.session_id, "finding_ids": ["gibtsnicht"],
            "status": "fixed"}))
        assert result["status"] == "error"
        assert "gibtsnicht" in result["error"]

    def test_partial_unknown_is_reported(self):
        from scout.bughunt.tools.session import bug_hunt_triage

        session, finding_id = self._session_with_finding()
        result = json.loads(bug_hunt_triage({
            "session_id": session.session_id,
            "finding_ids": [finding_id, "gibtsnicht"], "status": "fixed"}))
        assert result["status"] == "ok"
        assert result["updated"] == 1
        assert result["unknown_ids"] == ["gibtsnicht"]
        assert "warning" in result


# ======================================================================
# R9-27: history(limit)
# ======================================================================


class TestHistoryLimit:
    def test_negative_limit_is_rejected(self):
        from scout.bughunt.tools.history import bug_hunt_history

        result = json.loads(bug_hunt_history({"limit": -5}))
        assert result["status"] == "error"
        assert ">= 1" in result["error"]

    def test_non_numeric_limit_is_rejected(self):
        from scout.bughunt.tools.history import bug_hunt_history

        result = json.loads(bug_hunt_history({"limit": "viele"}))
        assert result["status"] == "error"


# ======================================================================
# R9-15: from_dict mit kaputtem Inhalt
# ======================================================================


class TestFromDictHardening:
    def test_broken_findings_become_list(self):
        from scout.bughunt import bughunt_core as core

        session = core.BugHuntSession.from_dict({
            "session_id": "abc", "findings": "kaputt", "scan_count": "viel"})
        assert session.findings == []
        assert session.scan_count == 0
        assert session.session_id == "abc"

    def test_unknown_keys_are_preserved_not_set(self):
        from scout.bughunt import bughunt_core as core

        session = core.BugHuntSession.from_dict({"session_id": "abc", "neu": 42})
        assert not hasattr(session, "neu")
        assert session.extra["neu"] == 42
        assert session.to_dict()["neu"] == 42

    def test_dunder_keys_are_not_applied(self):
        from scout.bughunt import bughunt_core as core

        session = core.BugHuntSession.from_dict({"__class__": int})
        assert isinstance(session, core.BugHuntSession)

    def test_non_dict_findings_are_dropped(self):
        from scout.bughunt import bughunt_core as core

        session = core.BugHuntSession.from_dict(
            {"findings": [{"title": "a"}, "b", None, 3]})
        assert len(session.findings) == 1


# ======================================================================
# R9-36: close() ist idempotent
# ======================================================================


class TestCloseIdempotent:
    def test_second_close_keeps_timestamp_and_summary(self):
        from scout.bughunt import bughunt_core as core

        session = core.BugHuntSession(project="/c")
        session.close("erste Fassung")
        first_at = session.closed_at
        session.close("")
        assert session.closed_at == first_at
        assert session.summary == "erste Fassung"

    def test_summary_can_be_filled_later(self):
        from scout.bughunt import bughunt_core as core

        session = core.BugHuntSession(project="/c")
        session.close("")
        session.close("nachgereicht")
        assert session.summary == "nachgereicht"


# ======================================================================
# R9-14: group_by=category kennt nicht-kanonische Kategorien
# ======================================================================


class TestReportCategoryGrouping:
    def test_non_canonical_category_is_shown(self):
        from scout.bughunt import bughunt_core as core

        session = core.BugHuntSession(project="/r")
        session.findings.append({"id": "f1", "title": "eigene Kategorie",
                                 "severity": "P3", "category": "eigene-kategorie",
                                 "status": "open"})
        report = core.generate_markdown_report(session, group_by="category")
        assert "Eigene-Kategorie" in report
        assert "eigene Kategorie" in report


# ======================================================================
# R9-30 / R9-18: start validiert den Pfad und raeumt auf
# ======================================================================


class TestStartValidation:
    def test_path_like_missing_project_warns(self):
        from scout.bughunt.tools.session import bug_hunt_start

        result = json.loads(bug_hunt_start({"project": "/gibt/es/nicht"}))
        assert "warning" in result
        assert "kein Verzeichnis" in result["warning"]

    def test_traversal_is_rejected(self):
        from scout.bughunt.tools.session import bug_hunt_start

        result = json.loads(bug_hunt_start({"project": "../etc"}))
        assert result["status"] == "error"
        assert "ungueltig" in result["error"]

    def test_cleanup_runs_on_start(self, monkeypatch):
        from scout.bughunt import bughunt_core as core
        from scout.bughunt.tools.session import bug_hunt_start

        calls = []
        monkeypatch.setattr(core, "cleanup_old_sessions",
                            lambda *a, **k: calls.append(1) or 0)
        result = json.loads(bug_hunt_start({"project": "nur-ein-name"}))
        assert "session_id" in result
        assert calls == [1]


# ======================================================================
# R9-39: P4 wird akzeptiert
# ======================================================================


class TestSeverityP4:
    def test_p4_is_stored_as_info(self):
        from scout.bughunt import bughunt_core as core
        from scout.bughunt.tools.session import bug_hunt_finding

        session = core.BugHuntSession(project="/p4")
        core.save_session(session)
        result = json.loads(bug_hunt_finding({
            "session_id": session.session_id, "title": "Kleinkram", "severity": "P4"}))
        assert result.get("error") is None
        stored = core.load_session(session.session_id)
        assert stored.findings[0]["severity"] == "INFO"

    def test_normalize_severity(self):
        from scout.bughunt import bughunt_core as core

        assert core.normalize_severity("p4") == "INFO"
        assert core.normalize_severity("p2") == "P2"
        assert core.normalize_severity(None) == ""


# ======================================================================
# R9-31: 'pruef' und 'prüf' treffen beide
# ======================================================================


class TestKeywordNormalization:
    @pytest.mark.parametrize("text", ["prüf das bitte", "pruf das bitte", "PRÜFEN"])
    def test_pruf_matches(self, text):
        from scout.bughunt.bughunt_hooks import _is_bughunt_related

        assert _is_bughunt_related(text)


# ======================================================================
# R9-26: research_delete raeumt den Schedule mit weg
# ======================================================================


class TestResearchDeleteSchedule:
    def test_schedule_entry_is_removed(self):
        from scout.research.tools import crud

        crud._register_schedule("abc123", "cannabis markt", "7d")
        assert "abc123" in (crud._read_json(crud._schedules_file()) or {})

        crud._write_json(crud.PLANS_DIR / "abc123.json", {"id": "abc123"})
        result = json.loads(crud.research_delete({"research_id": "abc123"}))
        assert result["status"] == "ok"
        assert result["deleted_schedule"] is True
        assert "abc123" not in (crud._read_json(crud._schedules_file()) or {})


# ======================================================================
# R9-23: null-Argumente stuerzen nicht mehr
# ======================================================================


class TestNullArguments:
    def test_research_delete_with_null_id(self):
        from scout.research.tools import crud

        result = json.loads(crud.research_delete({"research_id": None}))
        assert result["status"] == "error"
        assert "erforderlich" in result["error"]

    def test_research_start_with_null_query(self):
        from scout.research.tools import crud

        result = json.loads(crud.research_start({"query": None}))
        assert result["status"] == "error"

    def test_bughunt_list_with_null_session_id(self):
        from scout.bughunt.tools.session import bug_hunt_list

        result = json.loads(bug_hunt_list({"session_id": None}))
        assert result["status"] == "error"


# ======================================================================
# R9-29: kaputtes package.json wird gemeldet
# ======================================================================


class TestBrokenManifest:
    def test_parse_error_reaches_profile(self, tmp_path):
        from scout.shared.detectors.generic import GenericDependencyDetector

        (tmp_path / "package.json").write_text("{ kaputt", encoding="utf-8")
        detector = GenericDependencyDetector()
        assert detector.detect(tmp_path) == []
        assert detector.errors
        assert "package.json" in detector.errors[0]


# ======================================================================
# R9-35: eine validate_path-Implementierung
# ======================================================================


class TestValidatePathSingleSource:
    def test_tracking_delegates_to_persistence(self):
        from scout.bughunt.core import persistence, tracking

        for path in ("../etc/passwd", "ok/../x", "", "a" * 5000):
            assert tracking.validate_path(path) == persistence.validate_path(path)

    def test_backslash_traversal_is_caught(self):
        from scout.bughunt.core import persistence

        assert persistence.validate_path("..\\windows\\system32") is not None
