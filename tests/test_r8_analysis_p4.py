"""R8-Nachlauf P4 — Gruppe D-analysis + Formatvertrag (D-18, D-19, D-21, A-05).

Ein Test je Befund:
- D-18: analysis_diff.format wirkt — text rendert Zeilen, json bleibt Struktur.
- D-19: analysis_trend.intent wird gegen das Schema-Enum validiert.
- D-21: analysis_watch lehnt unbekannte action ab statt still zu "create"
        zu werden.
- A-05: namespaces._error traegt `message` UND `error` (gleicher Text), wie
        fmt_err — ein Consumer, der nur `message` liest, sieht nichts Leeres.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from scout import namespaces
from scout.analysis.tools.diff_trend_watch import (
    analysis_diff_tool,
    analysis_trend_tool,
    analysis_watch_tool,
)


# ---------------------------------------------------------------------------
# D-18 — format text/json sind nicht mehr identisch
# ---------------------------------------------------------------------------
def test_d18_diff_format_text_renders_lines_json_does_not():
    a = {"tool": "deadcode", "summary": {"orphans": 3, "files": 10}}
    b = {"tool": "deadcode", "summary": {"orphans": 5, "files": 12}}

    text = json.loads(analysis_diff_tool({"report_a": a, "report_b": b, "format": "text"}))
    as_json = json.loads(analysis_diff_tool({"report_a": a, "report_b": b, "format": "json"}))

    assert text["status"] == "ok", text
    assert as_json["status"] == "ok", as_json

    # Beide liefern die Struktur...
    assert text["changes"] and as_json["changes"]
    # ...aber nur text hat die menschenlesbare Zeilenform.
    assert "text" in text and "orphans" in text["text"]
    assert "~ summary.orphans" in text["text"]
    assert "text" not in as_json
    assert text["text"] != "" and "\n" in text["text"]

    # Der Parameter ist also wirksam: die Ausgaben unterscheiden sich.
    assert text["format"] == "text" and as_json["format"] == "json"
    assert text != as_json


def test_d18_diff_default_stays_text():
    out = json.loads(
        analysis_diff_tool(
            {"report_a": {"summary": {"x": 1}}, "report_b": {"summary": {"x": 2}}}
        )
    )
    assert out["status"] == "ok"
    assert out["format"] == "text"
    assert "text" in out


# ---------------------------------------------------------------------------
# D-19 — intent gegen das Schema-Enum validieren
# ---------------------------------------------------------------------------
def test_d19_trend_rejects_unknown_intent_with_allowed_list():
    out = json.loads(analysis_trend_tool({"intent": "covrage"}))
    assert out["status"] == "error", out
    message = out.get("message") or out.get("error") or ""
    assert "covrage" in message
    for allowed in ("code", "architecture", "deadcode", "report"):
        assert allowed in message, allowed


@pytest.mark.parametrize("intent", ["", "code", "architecture", "deadcode", "report"])
def test_d19_trend_accepts_schema_intents(intent, monkeypatch):
    monkeypatch.setattr("scout.shared.memory.search_memory", lambda *a, **k: [])
    out = json.loads(analysis_trend_tool({"intent": intent}))
    assert out["status"] == "ok", out
    assert out["intent"] == (intent or "all")


def test_d19_trend_filters_hits_with_declared_intent(monkeypatch):
    hits = [
        {"content": "a", "intent": "deadcode"},
        {"content": "b", "intent": "code"},
    ]
    monkeypatch.setattr("scout.shared.memory.search_memory", lambda *a, **k: hits)
    out = json.loads(analysis_trend_tool({"intent": "deadcode"}))
    assert out["status"] == "ok", out
    assert out["raw_history"] == "a"


# ---------------------------------------------------------------------------
# D-21 — unbekannte watch-action ist ein Fehler, kein create
# ---------------------------------------------------------------------------
def test_d21_watch_rejects_unknown_action():
    out = json.loads(analysis_watch_tool({"action": "delete", "path": "/tmp/x"}))
    assert out["status"] == "error", out
    message = out.get("message") or out.get("error") or ""
    assert "delete" in message
    for allowed in ("create", "list", "remove"):
        assert allowed in message, allowed


def test_d21_watch_create_still_requires_path():
    out = json.loads(analysis_watch_tool({"action": "create"}))
    assert out["status"] == "error", out
    assert "path" in (out.get("message") or out.get("error") or "").lower()


# ---------------------------------------------------------------------------
# A-05 — Dispatcher-Fehler tragen message UND error
# ---------------------------------------------------------------------------
def test_a05_dispatcher_error_carries_message_and_error():
    def handler(args, **kwargs):
        return json.dumps({"status": "ok"})

    tool = SimpleNamespace(
        name="demo_alpha",
        domain="demo",
        schema={
            "name": "demo_alpha",
            "description": "x",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
        description="x",
        handler=None,
        handler_module="x",
        handler_name="y",
    )
    spec = namespaces.build_dispatcher("demo", [tool], lambda t: handler)

    # Vertragsfehler (Pflichtparameter fehlt) — der Pfad ueber _error.
    out = json.loads(spec["handler"]({"op": "alpha"}))
    assert out["status"] == "error", out
    assert out["message"], out
    assert out["message"] == out["error"]

    # Und der Handler-Lookup-Fehlerpfad ebenfalls.
    out2 = json.loads(
        namespaces.build_dispatcher("demo", [tool], lambda t: None)["handler"](
            {"op": "alpha", "path": "/tmp/x"}
        )
    )
    assert out2["status"] == "error"
    assert out2["message"] == out2["error"] and out2["message"]
