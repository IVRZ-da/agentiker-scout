"""R2 (0.6.33): eine Fehlerklassifikation fuer alle Hooks.

Vorher gab es zwei Kopien mit auseinanderlaufenden Regeln:
``bughunt_hooks._is_error_result`` (nur JSON-Strings, kannte ``ok`` und
``record_status``) und ``research_hooks._is_error_result`` (auch dicts, kannte
nur ``status``). Hier steht die Vereinigung als Tabelle, plus der Nachweis,
dass beide Hooks dieselbe Funktion benutzen.
"""

import json

import pytest

from scout.bughunt import bughunt_hooks
from scout.research import research_hooks
from scout.shared import result as result_mod
from scout.shared.result import is_error_result

# (payload, erwartet)
CASES = [
    # --- explizites ok gewinnt gegen jeden Status ---
    ({"ok": True, "status": "failed"}, False),
    ({"ok": False, "status": "completed"}, True),
    ({"ok": True, "error": "partial failure"}, False),
    ({"ok": False}, True),
    # --- ok muss echtes bool sein (R8-04-Nit) ---
    ({"ok": 0, "status": "error"}, True),
    ({"ok": 1, "status": "ok"}, False),
    ({"ok": "yes", "status": "error"}, True),
    # --- record_status vor status (Datenstatus vs. Werkzeug-Verdikt) ---
    ({"record_status": "failed", "status": "completed"}, True),
    ({"record_status": "not_found"}, True),
    ({"record_status": "completed", "status": "error"}, False),
    # --- status: Fehlerwerte ---
    ({"status": "error"}, True),
    ({"status": "failed"}, True),
    ({"status": "failure"}, True),
    ({"status": "not_found"}, True),
    ({"status": " ERROR "}, True),
    # --- status: Erfolgswerte ---
    ({"status": "ok"}, False),
    ({"status": "success"}, False),
    ({"status": "completed"}, False),
    ({"status": "done"}, False),
    ({"status": "ok", "error": "partial failure"}, False),
    # --- status: unbekannt entscheidet nicht (kein "alles ausser ok") ---
    ({"status": "partial"}, False),
    ({"status": "planned"}, False),
    ({"status": ""}, False),
    ({}, False),
    # --- ohne bekannten Status entscheidet das error-Feld ---
    ({"error": "kaputt"}, True),
    ({"error": ""}, False),
    ({"error": None}, False),
    ({"status": "partial", "error": "kaputt"}, True),
    # --- Nicht-dicts sind kein Fehler ---
    ([], False),
    ([{"status": "error"}], False),
    ("[]", False),
    ("null", False),
    (42, False),
    (None, False),
    ("", False),
    ("irgendein Text mit error darin", False),
    ('{"status": "error"', False),  # kaputtes JSON
]


@pytest.mark.parametrize("payload,expected", CASES)
def test_predicate_dict(payload, expected):
    assert is_error_result(payload) is expected


@pytest.mark.parametrize(
    "payload,expected",
    [c for c in CASES if isinstance(c[0], (dict, list))],
)
def test_predicate_json_string_matches_dict(payload, expected):
    """Ein JSON-String wird geparst und liefert dasselbe Verdikt wie das dict."""
    assert is_error_result(json.dumps(payload)) is expected


@pytest.mark.parametrize(
    "payload,expected",
    [(c[0], c[1]) for c in CASES if isinstance(c[0], str)],
)
def test_predicate_raw_string(payload, expected):
    assert is_error_result(payload) is expected


def test_bughunt_hook_uses_shared_predicate():
    """Import-Identitaet: der Alias ist kein zweiter Code."""
    assert bughunt_hooks._is_error_result is result_mod.is_error_result


def test_research_hook_uses_shared_predicate():
    assert research_hooks.is_error_result is result_mod.is_error_result
    # Die lokale Kopie ist entfallen, nicht nur umbenannt.
    assert not hasattr(research_hooks, "_is_error_result")


def test_only_one_definition_in_repo():
    """Keine Datei ausser shared/result.py definiert die Funktion neu."""
    import inspect

    for module in (bughunt_hooks, research_hooks):
        source = inspect.getsource(module)
        assert "def _is_error_result" not in source
        assert "def is_error_result" not in source


def test_research_save_partial_payload_is_not_an_error():
    """Ein echter partial-Save (ohne error-Feld) bleibt ein Erfolg."""
    payload = {"research_id": "r1", "status": "partial", "sources_count": 3}
    assert is_error_result(json.dumps(payload)) is False


def test_fmt_research_status_roundtrip():
    """fmt_research_status setzt ok/record_status konsistent zur Klassifikation."""
    from scout import _fmt

    assert is_error_result(_fmt.fmt_research_status({"status": "failed"})) is True
    assert is_error_result(_fmt.fmt_research_status({"status": "not_found"})) is True
    assert is_error_result(_fmt.fmt_research_status({"status": "completed"})) is False
    assert is_error_result(_fmt.fmt_research_status({"research_id": "r1"})) is False
