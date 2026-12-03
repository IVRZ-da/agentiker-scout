"""Regressionstests Bughunt-Runde 5 — research-Domain.

Jeder Test prueft genau die Ebene, auf der der Befund sass, und ist ohne den
zugehoerigen Fix rot (Fix testweise auskommentiert, siehe Report).
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest
from scout.research import research_hooks as hooks
from scout.research.fetcher import Fetcher, Page
from scout.research.tools import base, export, search

# ---------------------------------------------------------------------------
# R5-19: Session-Ende ueberschreibt ein gespeichertes Ergebnis nicht
# ---------------------------------------------------------------------------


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


def test_session_end_keeps_existing_result(hook_env):
    results, plans = hook_env
    result = {
        "id": "r-1", "query": "echte Recherche", "status": "completed",
        "summary": "mit Inhalt", "findings": [{"finding": "belegt"}],
    }
    (results / "r-1.json").write_text(json.dumps(result), encoding="utf-8")
    (plans / "r-1.json").write_text(
        json.dumps({"id": "r-1", "query": "echte Recherche"}), encoding="utf-8")

    hooks._tool_call_tracker.update({"research_started": "r-1", "research_saved": False})
    hooks.on_session_end()

    saved = json.loads((results / "r-1.json").read_text(encoding="utf-8"))
    assert saved["status"] == "completed"
    assert saved["findings"] == [{"finding": "belegt"}]
    assert "_auto_saved" not in saved
    assert hooks._tool_call_tracker["research_started"] is None


# ---------------------------------------------------------------------------
# R5-07: Firecrawl-Zaehler erkennt alle drei Namensformen
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("tool_name", [
    "mcp_firecrawl_firecrawl_search",
    "mcp__firecrawl__firecrawl_search",
    "firecrawl_search",
])
def test_firecrawl_counter_accepts_all_name_forms(hook_env, tool_name):
    hooks._tool_call_tracker.update({"research_started": "r-7", "firecrawl_calls": []})

    hooks.on_post_tool_call(tool_name=tool_name)

    assert [c["tool"] for c in hooks._tool_call_tracker["firecrawl_calls"]] == [tool_name]


def test_partial_save_counts_host_namespace_calls(hook_env):
    results, plans = hook_env
    (plans / "r-8.json").write_text(json.dumps({
        "id": "r-8", "query": "Query", "created_at": "2026-12-01T00:00:00+00:00",
    }), encoding="utf-8")
    hooks._tool_call_tracker.update({"research_started": "r-8", "research_saved": False})

    hooks.on_post_tool_call(tool_name="mcp__firecrawl__firecrawl_search")
    hooks.on_post_tool_call(tool_name="mcp__firecrawl__firecrawl_scrape")
    hooks.on_post_tool_call(tool_name="firecrawl_search")
    hooks.on_post_tool_call(tool_name="code_search")  # Fremd-Tool, zaehlt nicht
    hooks.on_session_end()

    saved = json.loads((results / "r-8.json").read_text(encoding="utf-8"))
    assert saved["status"] == "partial"
    assert "3 Firecrawl-Tool-Calls getrackt" in saved["summary"]


# ---------------------------------------------------------------------------
# R5-21: _write_json ist atomar (kein halb geschriebenes JSON)
# ---------------------------------------------------------------------------


def test_write_json_keeps_old_content_when_write_fails(tmp_path, monkeypatch):
    target = tmp_path / "r-1.json"
    base._write_json(target, {"a": 1})

    real_write_text = Path.write_text

    def partial_then_fail(self, data, *args, **kwargs):
        real_write_text(self, data[:4], *args, **kwargs)  # halbe Datei
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", partial_then_fail)

    with pytest.raises(OSError):
        base._write_json(target, {"a": 2})

    monkeypatch.setattr(Path, "write_text", real_write_text)
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}
    assert list(tmp_path.glob("*.tmp")) == []


# ---------------------------------------------------------------------------
# R5-23: kaputte metadata (None / String) crasht scrape nicht
# ---------------------------------------------------------------------------


def _scrape(monkeypatch, body: dict) -> Page:
    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=0)
    monkeypatch.setattr(client, "_post", lambda path, payload: {"data": body})
    return client.scrape("https://a.test/seite")


@pytest.mark.parametrize("metadata", [None, "oops", 42])
def test_scrape_tolerates_non_dict_metadata(monkeypatch, metadata):
    page = _scrape(monkeypatch, {"markdown": "Inhalt", "metadata": metadata})

    assert page.content == "Inhalt"
    assert page.title == ""
    assert page.status == 200
    assert page.ok is True


# ---------------------------------------------------------------------------
# R5-42: 4xx/5xx sind keine gelesene Quelle
# ---------------------------------------------------------------------------


def test_scrape_marks_http_error_as_not_ok(monkeypatch):
    page = _scrape(monkeypatch, {
        "markdown": "<html>404 Not Found</html>",
        "metadata": {"statusCode": 404, "title": "Not Found"},
    })

    assert page.status == 404
    assert page.error == "HTTP 404"
    assert page.ok is False


def test_page_ok_rejects_error_status():
    assert Page(url="https://a.test", content="Inhalt", status=500).ok is False
    assert Page(url="https://a.test", content="Inhalt", status=200).ok is True


# ---------------------------------------------------------------------------
# R5-43: CSV-Batch-Export quotet Semikolon/Zeilenumbruch
# ---------------------------------------------------------------------------


def test_csv_export_quotes_delimiters(tmp_path, monkeypatch):
    results = tmp_path / "results"
    results.mkdir()
    data = {
        "id": "r-1",
        "query": "Docker; Kubernetes",
        "status": "completed",
        "tags": ["a;b"],
        "findings": [{"finding": "f"}],
        "sources": [],
        "summary": "Zeile1\nZeile2; mit Semikolon",
    }
    (results / "r-1.json").write_text(json.dumps(data), encoding="utf-8")

    monkeypatch.setattr(export, "RESULTS_DIR", results, raising=True)
    monkeypatch.setattr(export, "_list_results",
                        lambda: [{"research_id": "r-1"}], raising=True)

    payload = json.loads(export.research_export_all({"format": "csv"}))
    content = payload["content"]
    assert content.startswith("```csv\n")
    body = content[len("```csv\n"):].removesuffix("\n```")

    rows = list(csv.reader(io.StringIO(body), delimiter=";"))
    assert len(rows) == 2
    assert rows[0][0] == "research_id"
    assert rows[1][1] == "Docker; Kubernetes"
    assert rows[1][3] == "a;b"
    assert rows[1][6] == "Zeile1\nZeile2; mit Semikolon"


# ---------------------------------------------------------------------------
# R5-24: laufender Plan ohne jedes gespeicherte Ergebnis ist auffindbar
# ---------------------------------------------------------------------------


def test_search_finds_running_plan_without_results(tmp_path, monkeypatch):
    plans = tmp_path / "plans"
    results = tmp_path / "results"
    plans.mkdir()
    results.mkdir()
    (plans / "rid-1.json").write_text(json.dumps({
        "id": "rid-1",
        "query": "CBD Legalisierung Deutschland",
        "status": "planned",
        "created_at": "2026-12-01T10:00:00+00:00",
    }), encoding="utf-8")

    monkeypatch.setattr(search, "PLANS_DIR", plans, raising=True)
    monkeypatch.setattr(search, "RESULTS_DIR", results, raising=True)

    payload = json.loads(search.research_search({"query": "cbd legalisierung"}))

    assert [p["research_id"] for p in payload["in_progress"]] == ["rid-1"]


# ---------------------------------------------------------------------------
# R5-25: Datumsfilter mit Offset gegen naive Zeitstempel
# ---------------------------------------------------------------------------


def test_naive_saved_at_is_compared_against_aware_date_from():
    doc = {"saved_at": "2023-06-15T00:00:00"}  # naiv, z. B. aus altem Import
    assert search._filter_document(
        doc, None, None, "2024-01-01T00:00:00+00:00", None) is False


def test_naive_date_to_is_compared_against_aware_saved_at():
    doc = {"saved_at": "2023-06-15T00:00:00+00:00"}
    assert search._filter_document(
        doc, None, None, None, "2023-01-01T00:00:00") is False


def test_naive_saved_at_inside_range_is_kept():
    doc = {"saved_at": "2024-06-15T00:00:00"}
    assert search._filter_document(
        doc, None, None, "2024-01-01T00:00:00+00:00", "2024-12-31T00:00:00+00:00") is True
