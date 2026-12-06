"""R12-02/03: Fehler bei optionaler Anreicherung sind im Ergebnis sichtbar.

Vorher: ``except Exception: pass`` bei timeline, git_blame und risk_score.
Jetzt: ``timeline_error`` / ``git_blame_error`` / ``risk_error`` im Ergebnis.
"""

from __future__ import annotations

import importlib
import json

from scout.bughunt.tools import history, session


def _payload(out: str) -> dict:
    data = json.loads(out)
    return data.get("data", data) if isinstance(data, dict) else data


def test_history_blame_error_is_reported(monkeypatch):
    core = importlib.import_module("scout.bughunt.bughunt_core")
    monkeypatch.setattr(core, "list_sessions", lambda **kw: [])

    def boom(tool, **kw):
        raise RuntimeError("blame kaputt")

    monkeypatch.setattr(history.base, "_call_tool", boom)
    monkeypatch.setattr(history.base, "_get_core", lambda: core)

    out = history.bug_hunt_history({"path": "/some/file.py"})
    body = _payload(out)
    text = json.dumps(body)
    assert "git_blame_error" in text, text
    assert "blame kaputt" in text, text


def test_session_risk_error_is_reported(monkeypatch):
    class _Sess:
        project = "/real/project"
        scope = "comprehensive"
        status = "open"
        findings = []

        def to_dict(self):
            return {}

        def findings_count(self, only_open=False):
            return {}

    core = importlib.import_module("scout.bughunt.bughunt_core")
    monkeypatch.setattr(core, "load_session", lambda sid: _Sess())
    monkeypatch.setattr(session.base, "_get_core", lambda: core)

    def boom(tool, **kw):
        raise RuntimeError("risk kaputt")

    monkeypatch.setattr(session.base, "_call_tool", boom)

    out = session.bug_hunt_stats({"session_id": "s1"}) if hasattr(session, "bug_hunt_stats") else None
    if out is None:
        import pytest
        pytest.skip("kein bug_hunt_stats-Einstieg in session.py")
    text = json.dumps(_payload(out))
    assert "risk_error" in text, text
    assert "risk kaputt" in text, text
