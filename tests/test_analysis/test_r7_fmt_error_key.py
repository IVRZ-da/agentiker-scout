"""R7-21: research-Fehler tragen ``message``, der Dispatcher liest ``error``.

``fmt_err`` lieferte nur ``{"status": "error", "message": ...}``. Wer — wie der
Dispatcher selbst bei Vertragsfehlern (``namespaces._error``) — ``error`` liest,
bekam bei jedem Handler-Fehler einen leeren String (9 von 9 research-Fehlern).

ISOLIERT: ``tests/conftest.py`` legt einen ``_fmt``-Mock in ``sys.modules``; hier
wird das echte Modul getestet, deshalb wird der Mock temporär entfernt.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent.parent


@pytest.fixture(autouse=True)
def _fmt_isolation():
    old_fmt = sys.modules.pop("_fmt", None)
    old_scout_fmt = sys.modules.pop("scout._fmt", None)
    plugins_root = str(PLUGIN_ROOT.parent)
    if plugins_root not in sys.path:
        sys.path.insert(0, plugins_root)
    yield
    sys.modules.pop("scout._fmt", None)
    if old_fmt is not None:
        sys.modules["_fmt"] = old_fmt
    if old_scout_fmt is not None:
        sys.modules["scout._fmt"] = old_scout_fmt


def _real_fmt():
    import importlib

    import scout._fmt as fmt
    return importlib.reload(fmt)


def test_fmt_err_sets_error_key():
    fmt = _real_fmt()
    out = json.loads(fmt.fmt_err("boom"))

    assert out["status"] == "error"
    assert out["error"] == "boom"
    assert out["message"] == "boom"


def test_fmt_err_keeps_details():
    fmt = _real_fmt()
    out = json.loads(fmt.fmt_err("boom", details={"field": "path"}))

    assert out["error"] == "boom"
    assert out["details"] == {"field": "path"}


def test_handler_and_dispatcher_error_shapes_agree():
    """Ein Konsument darf nicht je nach Fehlerquelle einen anderen Key lesen."""
    from scout.namespaces import _error

    fmt = _real_fmt()
    handler_error = json.loads(fmt.fmt_err("kein Treffer"))
    dispatcher_error = json.loads(_error("kein Treffer", "research"))

    assert handler_error["error"] == dispatcher_error["error"] == "kein Treffer"
