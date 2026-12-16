"""Shared conftest for scout plugin tests.

Vereinheitlicht die Mock-Infrastruktur aus 3 Quell-Plugins.
Bietet MockPluginContext, MockRegistry und _fmt Mock.

Coverage wird vor sys.modules Shim gestartet, damit
auch ueber Shims geladene Module getrackt werden.

Verwendet tests/fakes/ fuer wiederverwendbare Mock-Factorys.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import types
import warnings
from pathlib import Path
from typing import Any

import pytest

# ─── Daten-Isolation (HART) ────────────────────────────────────────────
# MUSS vor jedem scout-Import stehen: shared/paths.py loest DATA_ROOT beim
# Import auf. Ohne diese Zeile schreiben Tests in die echten Nutzdaten —
# historisch sind so ueber 1100 Session-Leichen im Plugin-Verzeichnis
# entstanden.
_TEST_DATA_DIR = Path(tempfile.mkdtemp(prefix="scout-testdata-"))
os.environ["SCOUT_DATA_DIR"] = str(_TEST_DATA_DIR)


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    """Testdaten-Verzeichnis am Ende entfernen."""
    shutil.rmtree(_TEST_DATA_DIR, ignore_errors=True)


# Coverage wird via --cov (pytest-cov) gemessen — KEINE manuelle Coverage
# Manuelle coverage.Coverage() in conftest kollidiert mit pytest-cov
# siehe https://github.com/nedbat/coveragepy/issues/1582
from tests.fakes import (  # noqa: E402
    MockPluginContext,
    MockRegistry,
    create_fmt_mock,
    create_registry,
)

# ─── DeprecationWarning-Filter (importlib __package__ != __spec__.parent) ─
warnings.filterwarnings("ignore", message=".*__package__.*")

# ─── sys.modules Injection (Rueckwaertskompatibilitaet fuer ~50 Test-Dateien)
# Wird schrittweise durch pytest Fixtures + fakes/ ersetzt.
# ─────────────────────────────────────────────────────────────────────

def _install_fmt_mock() -> None:
    """Install _fmt mock using tests/fakes/ factory.

    Ueberschreibt sys.modules["scout._fmt"] falls bereits geladen.
    """
    fm = create_fmt_mock()
    fmt_mod = types.ModuleType("scout._fmt")
    fmt_mod.fmt_ok = fm["fmt_ok"]
    fmt_mod.fmt_err = fm["fmt_err"]
    fmt_mod.fmt_markdown = fm["fmt_markdown"]
    fmt_mod.fmt_warn = fm["fmt_warn"]
    fmt_mod.fmt_info = lambda msg, data=None: json.dumps(
        {"status": "info", "message": msg, **(data or {})}, ensure_ascii=False
    )
    fmt_mod.fmt_json = lambda data: json.dumps(
        data, ensure_ascii=False, indent=2, default=str
    )
    fmt_mod.fmt_table = lambda *a, **kw: ""
    fmt_mod.fmt_code = lambda code, lang="", **kw: f"```{lang}\n{code}\n```"
    fmt_mod.fmt_research_status = lambda d, title=None: json.dumps(
        {"status": "ok", **(d or {})}, ensure_ascii=False
    )
    # response_format-Helfer: ans echte Modul delegieren (Logik nicht doppeln)
    fmt_mod.condense = fm["condense"]
    fmt_mod.condense_json = fm["condense_json"]
    fmt_mod.wants_concise = fm["wants_concise"]
    sys.modules["_fmt"] = fmt_mod
    sys.modules["scout._fmt"] = fmt_mod


_install_fmt_mock()

# ─── Hermes Module Mocks (fuer registry.dispatch, PluginContext etc.) ─────

_hermes = types.ModuleType("hermes_cli")
_hermes.plugins = types.ModuleType("hermes_cli.plugins")
_hermes.plugins.PluginContext = MockPluginContext
sys.modules["hermes_cli"] = _hermes
sys.modules["hermes_cli.plugins"] = _hermes.plugins

# Plugin-Registry: EINE Modul-Instanz fuer alle Testpfade.
# Das Plugin importiert 'scout.shared.registry'; der historische Pfad
# 'tools.registry' zeigt auf dasselbe Modulobjekt, damit bestehende Tests, die
# sys.modules["tools.registry"] patchen, weiterhin den echten Dispatch treffen.
import scout.shared.registry as _plugin_registry_mod  # noqa: E402

_tools_mod = types.ModuleType("tools")
_tools_mod.registry = _plugin_registry_mod
sys.modules["tools"] = _tools_mod
sys.modules["tools.registry"] = _plugin_registry_mod

# Eintraege mit statischen Handlern (kein self!)
_dispatch_registry = _plugin_registry_mod.registry
_dispatch_registry._entries = {}


# ─── _KEEP: Module die von mock nicht ueberschrieben werden duerfen ─────
_KEEP = frozenset({
    "scout",
    "scout.shared",
    "scout.shared.detectors",
    "scout.shared.registry",
    "scout.analysis",
    "scout.analysis.tools",
    "scout.bughunt",
    "scout.bughunt.core",
    "scout.bughunt.core.model",
    "scout.research",
    "scout.research.tools",
    "scout._fmt",
})


# =====================================================================
# pytest Fixtures (statt sys.modules Shims)
# =====================================================================


@pytest.fixture
def mock_registry() -> MockRegistry:
    """Erzeugt eine frische MockRegistry fuer Tests.

    Nutze parametrisiert: mock_registry mit with_devtools=True
    """
    return create_registry()


@pytest.fixture
def mock_registry_with_devtools() -> MockRegistry:
    """MockRegistry mit verfuegbaren Chrome DevTools MCP Tools."""
    return create_registry(with_devtools=True)


@pytest.fixture
def mock_fmt() -> dict[str, Any]:
    """Liefert _fmt Mock-Funktionen (fmt_ok, fmt_err, ...)."""
    return create_fmt_mock()


@pytest.fixture
def mock_plugin_context() -> MockPluginContext:
    """Erzeugt einen MockPluginContext fuer register()-Tests."""
    return MockPluginContext()


@pytest.fixture
def real_registry():
    """Erzeugt eine RealDispatchRegistry mit echten Scout-Tool-Handlern.

    Registriert ausgewählte Handler aus analysis_tools.TOOL_HANDLERS.
    sys.modules-Patching übernimmt test_integration.py selbst.
    """
    from scout.analysis.analysis_tools import TOOL_HANDLERS as ANALYSIS_HANDLERS
    from tests.fakes import RealDispatchRegistry

    reg = RealDispatchRegistry()
    for tool_name in ("analysis_diff", "analysis_report", "analysis_inspect",
                      "analysis_architecture", "analysis_deadcode",
                      "analysis_performance", "analysis_security",
                      "analysis_framework", "analysis_risk", "analysis_review"):
        if tool_name in ANALYSIS_HANDLERS:
            schema, handler = ANALYSIS_HANDLERS[tool_name]
            reg.register(tool_name, handler, schema)

    return reg


@pytest.fixture(autouse=True)
def research_retry_delay_zero(monkeypatch):
    """R22-D1: Such-Retry wartet im Betrieb 2 s — im Test auf 0 setzen.

    Tests, die das Nachfassen zaehlen, setzen den Wert selbst (0) und
    pruefen die Aufrufzahl statt der Wartezeit.
    """
    from scout.research import orchestrator

    monkeypatch.setattr(orchestrator, "SEARCH_RETRY_DELAY", 0.0)
