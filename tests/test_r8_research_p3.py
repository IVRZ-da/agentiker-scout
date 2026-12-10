"""Runde 8, P3-Gruppe D (research): D-04 bis D-08.

Deckt die fuenf P3-Befunde aus ``befund-d.md`` ab:

* D-04 ``findings[].sources`` als String wurde zeichenweise zerlegt.
* D-05 ``findings`` als Dict/blanker String verschwand still (Save meldete
  ``completed`` mit ``findings_count: 0``).
* D-06 ``metadata`` ohne ``statusCode`` machte eine geladene Seite zum Fehler.
* D-07 ``_post`` verwarf den Fehlergrund (404 == Timeout == kaputtes JSON).
* D-08 Retry-Kette kostete ~77,5 s pro URL, wenn Firecrawl nicht antwortet.

Kein Test geht ins Netz: ``urlopen`` ist ersetzt, ``time.sleep``/
``time.monotonic`` fuer D-08 durch eine Fake-Uhr (Laufzeit wird simuliert
gemessen, es wird nicht gewartet).
"""

from __future__ import annotations

import json
import urllib.error

import pytest

from scout.research import fetcher as fetcher_mod
from scout.research.fetcher import Fetcher
from scout.research.tools import crud as crud_mod
from scout.research.tools.crud import _normalize_findings


def _report(findings):
    """``(liste, warnings)`` — toleriert den Alt-Stand (nur Liste).

    Damit bleibt die Datei auch gegen v0.6.30 importierbar und der Rot-Beleg
    zeigt echte Assertion-Fehler statt eines Collection-Errors.
    """
    fn = getattr(crud_mod, "_normalize_findings_report", None)
    if fn is not None:
        return fn(findings)
    return _normalize_findings(findings), []


# ---------------------------------------------------------------------------
# Helfer
# ---------------------------------------------------------------------------

class _FakeResponse:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self, n: int = -1) -> bytes:
        # R21-C2: verbrauchend wie HTTPResponse — sonst liefe die
        # Leseschleife in _read_body bis zum Groessendeckel.
        if n < 0:
            data, self._payload = self._payload, b""
            return data
        data, self._payload = self._payload[:n], self._payload[n:]
        return data

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("http://firecrawl.test", code, "kaputt", {}, None)


def _urlopen_returning(payload: dict):
    def fake(request, timeout=None):  # noqa: ARG001
        return _FakeResponse(json.dumps(payload).encode("utf-8"))

    return fake


@pytest.fixture
def crud_env(tmp_path, monkeypatch):
    """crud mit tmp-Verzeichnissen und stillem Tracker."""
    import scout.research.tools.crud as crud_mod

    plans = tmp_path / "plans"
    results = tmp_path / "results"
    plans.mkdir()
    results.mkdir()
    monkeypatch.setattr(crud_mod, "PLANS_DIR", plans)
    monkeypatch.setattr(crud_mod, "RESULTS_DIR", results)
    monkeypatch.setattr(crud_mod, "reset_tracker", lambda rid=None: None)
    return crud_mod, plans, results


def _save(crud_mod, plans, rid: str, **args) -> dict:
    (plans / f"{rid}.json").write_text(json.dumps({
        "id": rid, "query": "R8 P3 Test", "depth": 1,
        "created_at": "2026-01-01T00:00:00+00:00",
    }))
    payload = {"research_id": rid, "summary": "Zusammenfassung", **args}
    return json.loads(crud_mod.research_save(payload))


# ---------------------------------------------------------------------------
# D-04: sources als String
# ---------------------------------------------------------------------------

def test_d04_string_sources_is_one_source_not_characters():
    normalized = _normalize_findings([
        {"finding": "A", "sources": "https://a.example"},
        {"finding": "B", "sources": ["https://b.example"]},
    ])

    assert normalized[0]["sources"] == ["https://a.example"]
    assert normalized[1]["sources"] == ["https://b.example"]
    # Kein Ein-Zeichen-Zerlegen mehr.
    assert all(len(s) > 1 for s in normalized[0]["sources"])


def test_d04_comma_string_splits_and_junk_is_dropped():
    normalized = _normalize_findings([
        {"finding": "A", "sources": "https://a.example, https://b.example"},
        {"finding": "B", "sources": 42},
        {"finding": "C", "sources": None},
    ])

    assert normalized[0]["sources"] == ["https://a.example", "https://b.example"]
    assert normalized[1]["sources"] == []
    assert normalized[2]["sources"] == []


def test_d04_save_persists_sources_as_urls(crud_env):
    crud_mod, plans, results = crud_env

    _save(crud_mod, plans, "d04save", findings=[
        {"finding": "A", "sources": "https://a.example"},
    ])

    stored = json.loads((results / "d04save.json").read_text())
    assert stored["findings"][0]["sources"] == ["https://a.example"]


# ---------------------------------------------------------------------------
# D-05: findings als Dict / blanker String
# ---------------------------------------------------------------------------

def test_d05_dict_findings_becomes_single_finding():
    normalized, warnings = _report({"title": "Einzelbefund"})

    assert normalized == [{"finding": "Einzelbefund", "sources": []}]
    assert warnings == []


def test_d05_nonempty_string_findings_is_kept():
    normalized, warnings = _report("ein blanker Satz")

    assert normalized == [{"finding": "ein blanker Satz", "sources": []}]
    assert warnings == []


def test_d05_blank_and_invalid_entries_are_reported():
    normalized, warnings = _report(["ok", "   ", 123])

    assert [f["finding"] for f in normalized] == ["ok"]
    assert len(warnings) == 2
    assert "leerer String" in warnings[0]
    assert "Typ int" in warnings[1]


def test_d05_save_reports_dropped_entries(crud_env):
    crud_mod, plans, _ = crud_env

    result = _save(crud_mod, plans, "d05save", findings="   ")

    assert "error" not in result
    assert result["findings_count"] == 0
    assert result["dropped"] >= 1
    assert result["warnings"], "verworfene findings muessen sichtbar sein"


def test_d05_save_with_findings_dict_counts_one(crud_env):
    crud_mod, plans, results = crud_env

    result = _save(crud_mod, plans, "d05dict", findings={"title": "Einzelbefund"})

    assert "error" not in result
    assert result["findings_count"] == 1
    assert result["dropped"] == 0
    stored = json.loads((results / "d05dict.json").read_text())
    assert stored["findings"] == [{"finding": "Einzelbefund", "sources": []}]


# ---------------------------------------------------------------------------
# D-06: metadata ohne statusCode
# ---------------------------------------------------------------------------

def test_d06_metadata_without_statuscode_is_a_loaded_page(monkeypatch):
    payload = {"data": {
        "markdown": "x" * 300,
        "metadata": {"title": "ohne Status"},
    }}
    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen", _urlopen_returning(payload))

    page = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=0).scrape(
        "https://a.test/x")

    assert page.status == 200
    assert page.error == ""
    assert page.ok is True


def test_d06_explicit_failure_codes_stay_errors(monkeypatch):
    def fake_for(status):
        return _urlopen_returning({"data": {
            "markdown": "x" * 300,
            "metadata": {"statusCode": status},
        }})

    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen", fake_for(0))
    zero = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=0).scrape("https://a.test/z")
    assert zero.status == 0
    assert zero.ok is False
    assert zero.error

    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen", fake_for(404))
    not_found = Fetcher(base_url="http://firecrawl.test", timeout=1.0,
                        retries=0).scrape("https://a.test/404")
    assert not_found.status == 404
    assert not_found.ok is False
    assert not_found.error == "HTTP 404"


# ---------------------------------------------------------------------------
# D-07: Fehlergrund klassifizieren
# ---------------------------------------------------------------------------

def test_d07_http_error_reason(monkeypatch):
    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen",
                        lambda request, timeout=None: (_ for _ in ()).throw(_http_error(404)))
    monkeypatch.setattr(fetcher_mod.time, "sleep", lambda _s: None)

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=2)
    page = client.scrape("https://a.test/fehlt")

    assert page.error == "keine Antwort"
    assert page.reason == "http_404"
    assert page.as_dict()["reason"] == "http_404"
    assert client.last_error == "http_404"


def test_d07_server_error_reason_and_retry(monkeypatch):
    calls: list[int] = []

    def fake(request, timeout=None):  # noqa: ARG001
        calls.append(1)
        raise _http_error(503)

    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen", fake)
    monkeypatch.setattr(fetcher_mod.time, "sleep", lambda _s: None)

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=1)
    page = client.scrape("https://a.test/503")

    assert page.reason == "http_503"
    assert len(calls) == 2  # 5xx bleibt wiederholbar


def test_d07_timeout_reason(monkeypatch):
    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen",
                        lambda request, timeout=None: (_ for _ in ()).throw(TimeoutError("zu langsam")))
    monkeypatch.setattr(fetcher_mod.time, "sleep", lambda _s: None)

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=0)
    assert client.scrape("https://a.test/slow").reason == "timeout"


def test_d07_wrapped_timeout_reason(monkeypatch):
    err = urllib.error.URLError(TimeoutError("zu langsam"))
    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen",
                        lambda request, timeout=None: (_ for _ in ()).throw(err))
    monkeypatch.setattr(fetcher_mod.time, "sleep", lambda _s: None)

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=0)
    assert client.scrape("https://a.test/slow").reason == "timeout"


def test_d07_no_answer_reason(monkeypatch):
    err = urllib.error.URLError(ConnectionRefusedError("refused"))
    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen",
                        lambda request, timeout=None: (_ for _ in ()).throw(err))
    monkeypatch.setattr(fetcher_mod.time, "sleep", lambda _s: None)

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=0)
    assert client.scrape("https://a.test/down").reason == "no_answer"


def test_d07_bad_json_reason(monkeypatch):
    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen",
                        lambda request, timeout=None: _FakeResponse(b"kein json"))
    monkeypatch.setattr(fetcher_mod.time, "sleep", lambda _s: None)

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=2)
    page = client.scrape("https://a.test/kaputt")

    assert page.reason == "bad_json"
    assert page.error == "keine Antwort"


def test_d07_search_sets_last_error(monkeypatch):
    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen",
                        lambda request, timeout=None: (_ for _ in ()).throw(_http_error(404)))
    monkeypatch.setattr(fetcher_mod.time, "sleep", lambda _s: None)

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=0)

    assert client.search("frage") == []
    assert client.last_error == "http_404"


# ---------------------------------------------------------------------------
# D-08: Laufzeit im Fehlerfall
# ---------------------------------------------------------------------------

class _FakeClock:
    """Ersetzt time.monotonic/sleep — kein echter Wartevorgang."""

    def __init__(self, start: float = 1000.0):
        self.now = start
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_d08_dead_endpoint_costs_under_25_seconds(monkeypatch):
    clock = _FakeClock()
    attempt_timeouts: list[float] = []

    def fake(request, timeout=None):  # noqa: ARG001
        attempt_timeouts.append(timeout)
        clock.now += timeout  # der Versuch verbraucht genau sein Timeout
        raise TimeoutError("keine Antwort")

    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen", fake)
    monkeypatch.setattr(fetcher_mod.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(fetcher_mod.time, "sleep", clock.sleep)
    monkeypatch.delenv(fetcher_mod.ENV_TIMEOUT, raising=False)
    monkeypatch.delenv(fetcher_mod.ENV_BUDGET, raising=False)

    client = Fetcher(base_url="http://firecrawl.test")
    started = clock.now
    page = client.scrape("https://a.test/tot")
    elapsed = clock.now - started

    assert page.ok is False
    assert page.reason == "timeout"
    # Vorher: 3x25 s + 2,5 s Backoff = 77,5 s pro URL.
    assert elapsed < 25.0, f"Fehlerkette zu langsam: {elapsed:.1f}s"
    assert elapsed <= fetcher_mod.DEFAULT_BUDGET + 0.001
    assert 1 <= len(attempt_timeouts) <= 3
    assert all(t <= fetcher_mod.DEFAULT_TIMEOUT for t in attempt_timeouts)


def test_d08_small_timeout_budget_caps_attempts(monkeypatch):
    clock = _FakeClock()
    attempt_timeouts: list[float] = []

    def fake(request, timeout=None):  # noqa: ARG001
        attempt_timeouts.append(timeout)
        clock.now += timeout
        raise TimeoutError("keine Antwort")

    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen", fake)
    monkeypatch.setattr(fetcher_mod.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(fetcher_mod.time, "sleep", clock.sleep)

    client = Fetcher(base_url="http://firecrawl.test", timeout=10.0, retries=5, budget=12.0)
    started = clock.now
    client.scrape("https://a.test/tot")
    elapsed = clock.now - started

    assert elapsed <= 12.0 + 0.001
    assert all(t <= 10.0 for t in attempt_timeouts)


def test_d08_client_error_not_retried(monkeypatch):
    calls: list[int] = []

    def fake(request, timeout=None):  # noqa: ARG001
        calls.append(1)
        raise _http_error(400)

    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen", fake)
    monkeypatch.setattr(fetcher_mod.time, "sleep", lambda _s: None)

    client = Fetcher(base_url="http://firecrawl.test", timeout=1.0, retries=2)

    assert client.scrape("https://a.test/400").reason == "http_400"
    assert len(calls) == 1


def test_d08_success_path_unchanged(monkeypatch):
    calls: list[float] = []

    def fake(request, timeout=None):
        calls.append(timeout)
        return _FakeResponse(json.dumps({"data": {
            "markdown": "Inhalt",
            "metadata": {"statusCode": 200, "title": "Seite"},
        }}).encode("utf-8"))

    monkeypatch.setattr(fetcher_mod.urllib.request, "urlopen", fake)
    monkeypatch.delenv(fetcher_mod.ENV_TIMEOUT, raising=False)
    monkeypatch.delenv(fetcher_mod.ENV_BUDGET, raising=False)

    client = Fetcher(base_url="http://firecrawl.test")
    page = client.scrape("https://a.test/ok")

    assert page.ok is True
    assert page.title == "Seite"
    assert page.content == "Inhalt"
    assert page.reason == ""
    assert len(calls) == 1
    assert calls[0] == fetcher_mod.DEFAULT_TIMEOUT
