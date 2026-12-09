"""R14-19 + R14-32: research-Vertraege (idempotente Planung, Statusvokabular)."""
from __future__ import annotations

import json

from scout.research.tools.schedule import research_schedule
from scout.research.tools.search import research_status


def call(handler, args):
    out = handler(args)
    return json.loads(out) if isinstance(out, str) else out


def test_schedule_is_idempotent_for_same_input():
    """Gleicher Name/Query/Intervall -> gleiche research_id (kein zweiter Plan)."""
    args = {"query": "Cannabis CBN Studien", "interval": "weekly", "name": "CBN-Watch"}
    first = call(research_schedule, args)
    second = call(research_schedule, dict(args))
    assert first["research_id"] == second["research_id"]


def test_schedule_differs_for_different_interval():
    a = call(research_schedule, {"query": "q", "interval": "daily", "name": "n"})
    b = call(research_schedule, {"query": "q", "interval": "weekly", "name": "n"})
    assert a["research_id"] != b["research_id"]


def test_unknown_status_uses_error_vocabulary():
    """R14-32: nicht gefunden ist status=error + code=not_found, nicht 'not_found'."""
    out = call(research_status, {"research_id": "gibtsnicht"})
    assert out["status"] == "error"
    assert out["code"] == "not_found"
    assert out["ok"] is False


def test_not_found_keeps_record_status_not_found():
    """R15-16: fmt_research_status leitete record_status aus status ab und
    ueberschrieb das explizite 'not_found' mit 'error'."""
    out = call(research_status, {"research_id": "gibtsnicht"})
    assert out["status"] == "error"
    assert out["code"] == "not_found"
    assert out["record_status"] == "not_found"
