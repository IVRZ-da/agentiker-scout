"""R11-Regressionen: Rest (Fixwelle 4, 0.6.40).

* R11-07 Framework-Filter: leerer Name matcht nichts, String statt Liste.
* R11-08 Sprachfilter: 'python ' und 'PHP' werden normalisiert.
* S2-02 Fixture-Erkennung: conftest.py/Wurzel-Tests + Marker im Docstring.
* R11-09 inspect auf Verzeichnis inspiziert alle Quelldateien.
* R11-12 Analysis-Security schreibt nicht in fremde Hunt-Sessions.
* R11-04 subprocess-Liste ohne shell=True ist keine Command Injection.
* S3-03 None aus dispatch ist ein Ausfall, kein Erfolg.
* S3-07 Persistenz-Ausfall wird gewarnt statt verschwiegen.
* S3-08 Intent matcht Wortanfaenge, nicht Wortinneres.
* S3-09 expanduser-Fehler killt nicht den Plugin-Import.
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
if str(PLUGIN_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT.parent))

from scout.analysis.tools import base as analysis_base  # noqa: E402
from scout.analysis.tools import inspect as inspect_mod  # noqa: E402
from scout.bughunt import bughunt_hooks  # noqa: E402
from scout.shared import intent as intent_mod  # noqa: E402
from scout.shared import memory as memory_mod  # noqa: E402
from scout.shared import paths as paths_mod  # noqa: E402
from scout.shared import patterns as patterns_mod  # noqa: E402
from scout.shared.detectors import base as detector_base  # noqa: E402

# ---------------------------------------------------------------------------
# R11-07 / R11-08: Pattern-Filter
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_patterns(monkeypatch):
    pool = [
        {"pattern_id": "GEN", "scan_language": "python", "scan_file_glob": "**/*.py"},
        {"pattern_id": "FAST", "scan_language": "python", "scan_file_glob": "**/*.py",
         "frameworks": ["fastapi"]},
        {"pattern_id": "DJ", "scan_language": "python", "scan_file_glob": "**/*.py",
         "frameworks": ["django"]},
    ]
    monkeypatch.setattr(patterns_mod, "_load_patterns", lambda: [dict(p) for p in pool])
    return pool


def test_framework_filter_ignores_empty_name(fake_patterns):
    ids = [p["pattern_id"] for p in patterns_mod.get_patterns_for_frameworks(
        {"backend": [{"name": ""}]})]
    assert ids == ["GEN"], ids


def test_framework_filter_keeps_matching_framework(fake_patterns):
    ids = [p["pattern_id"] for p in patterns_mod.get_patterns_for_frameworks(
        {"backend": [{"name": "FastAPI"}]})]
    assert ids == ["GEN", "FAST"], ids


def test_framework_filter_accepts_string_list(fake_patterns):
    ids = [p["pattern_id"] for p in patterns_mod.get_patterns_for_frameworks(
        {"backend": ["django"]})]
    assert ids == ["GEN", "DJ"], ids


def test_language_filter_is_normalized(fake_patterns):
    assert patterns_mod.get_patterns_for_analysis("python ") == \
        patterns_mod.get_patterns_for_analysis("python")
    assert patterns_mod.get_patterns_for_analysis(" PYTHON ") != []
    assert patterns_mod.get_patterns_for_analysis("python") != []


def test_unknown_language_returns_empty_not_crash(fake_patterns):
    assert patterns_mod.get_patterns_for_analysis("cobol") == []


# ---------------------------------------------------------------------------
# S2-02: Fixture-Erkennung
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("rel", [
    "conftest.py", "test_scan.py", "scan_test.py",
    "tests/test_x.py", "e2e/login.spec.ts", "src/app.test.tsx",
])
def test_root_level_test_files_are_fixtures(rel, tmp_path):
    assert detector_base._is_fixture_content(rel, tmp_path / rel) is True


@pytest.mark.parametrize("rel", ["src/main.py", "backend/server.js", "setup.py"])
def test_regular_sources_are_not_fixtures(rel, tmp_path):
    assert detector_base._is_fixture_content(rel, tmp_path / rel) is False


def test_marker_in_docstring_is_not_an_import():
    content = '"""\nfrom fastapi import FastAPI\n"""\nimport os\n'
    assert detector_base._marker_hit(content, "from fastapi import") is False


def test_marker_in_code_is_an_import():
    content = 'import os\nfrom fastapi import FastAPI\n'
    assert detector_base._marker_hit(content, "from fastapi import") is True


def test_marker_after_docstring_still_hits():
    content = '"""Modul."""\nfrom fastapi import FastAPI\n'
    assert detector_base._marker_hit(content, "from fastapi import") is True


# ---------------------------------------------------------------------------
# R11-09: inspect auf Verzeichnis
# ---------------------------------------------------------------------------


def test_inspect_directory_aggregates_symbols(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("def alpha():\n    pass\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("def beta():\n    pass\n", encoding="utf-8")

    calls = []

    def fake_call(name, **kwargs):
        calls.append((name, kwargs.get("path")))
        return {"symbols": [{"name": "x", "line": 1}]}

    monkeypatch.setattr(inspect_mod, "_call_tool", fake_call)
    monkeypatch.setattr(inspect_mod, "_persist_analysis", lambda *a, **k: None)
    monkeypatch.setattr(inspect_mod, "_clear_symbol_line_cache", lambda: None)

    raw = inspect_mod.analysis_inspect_tool({"path": str(tmp_path), "persist": False})
    out = json.loads(raw) if isinstance(raw, str) else raw

    report = out.get("report", out)
    assert report["scope"] == "directory"
    assert report["files_considered"] == 2
    symbols = report["layers"]["1_symbols"]["symbols"]
    assert {s["file"] for s in symbols} == {"a.py", "b.py"}
    assert "note" in report["layers"]


# ---------------------------------------------------------------------------
# R11-04: Command-Injection-Gegenprobe
# ---------------------------------------------------------------------------


def test_subprocess_list_is_not_command_injection(tmp_path):
    src = tmp_path / "mod.py"
    src.write_text(
        "import subprocess\n"
        "r = subprocess.run(['grep', 'x', '.'], capture_output=True)\n",
        encoding="utf-8",
    )
    finding = {"rule": "COMMAND_INJECTION-1", "file": str(src), "line": 2}
    assert bughunt_hooks._verify_command_injection(finding) is False


def test_shell_true_is_command_injection(tmp_path):
    src = tmp_path / "mod.py"
    src.write_text(
        "import subprocess\n"
        "r = subprocess.run(cmd, shell=True)\n",
        encoding="utf-8",
    )
    finding = {"rule": "COMMAND_INJECTION-1", "file": str(src), "line": 2}
    assert bughunt_hooks._verify_command_injection(finding) is True


def test_unrelated_rule_is_kept(tmp_path):
    finding = {"rule": "SQL_INJECTION", "file": "/nicht/da.py", "line": 1}
    assert bughunt_hooks._verify_command_injection(finding) is True


# ---------------------------------------------------------------------------
# R11-12: keine Findings in fremde Hunt-Session
# ---------------------------------------------------------------------------


class _FakeSession:
    def __init__(self, project="/repo", scope="auto", session_id="auto1"):
        self.project = project
        self.scope = scope
        self.session_id = session_id
        self.findings = []

    def add_finding(self, finding):
        self.findings.append(finding)


class _FakeTracker:
    def __init__(self, active=None):
        self.active_session_id = active
        self.started = []

    def is_active(self):
        return self.active_session_id is not None

    def start(self, sid):
        self.started.append(sid)
        self.active_session_id = sid


def test_analysis_security_does_not_touch_hunt_session(monkeypatch):
    hunt = _FakeSession(project="/repo-hunt", scope="comprehensive", session_id="hunt1")
    tracker = _FakeTracker(active="hunt1")
    saved = []
    created = []

    monkeypatch.setattr(bughunt_hooks, "_AUTO_FINDING_CACHE", {})
    # Modul zur Testzeit holen: eine andere Fixture kann den Eintrag in
    # sys.modules ersetzen (eigene Modulidentitaet), dann gingen Patches am
    # beim Import geholten Objekt ins Leere.
    core = importlib.import_module("scout.bughunt.bughunt_core")
    monkeypatch.setattr(core, "get_tracker", lambda: tracker)
    monkeypatch.setattr(core, "list_sessions", lambda: [
        {"session_id": "hunt1", "project": "/repo-hunt", "status": "open",
         "scope": "comprehensive"}])
    monkeypatch.setattr(core, "load_session", lambda sid: hunt if sid == "hunt1" else None)
    monkeypatch.setattr(core, "BugHuntSession",
                        lambda project, scope: created.append(_FakeSession(project, scope)) or created[-1])
    monkeypatch.setattr(core, "save_session", lambda s: saved.append(s) or s.session_id)

    result = json.dumps({"findings": {"cmd": [{
        "rule": "SQL_INJECTION", "severity": "HIGH", "title": "SQLi",
        "file": "/repo/a.py", "line": 3, "description": "x"}]}})
    bughunt_hooks._auto_create_findings_from_security(result, {"path": "/repo-hunt"})

    assert hunt.findings == [], "fremde Hunt-Session wurde veraendert"
    assert created and created[0].findings, "keine auto-Session mit Findings"


def test_analysis_security_uses_own_auto_session(monkeypatch):
    auto = _FakeSession(project="/repo-auto", scope="auto", session_id="auto1")
    tracker = _FakeTracker(active="auto1")
    saved = []

    monkeypatch.setattr(bughunt_hooks, "_AUTO_FINDING_CACHE", {})
    # Modul zur Testzeit holen: eine andere Fixture kann den Eintrag in
    # sys.modules ersetzen (eigene Modulidentitaet), dann gingen Patches am
    # beim Import geholten Objekt ins Leere.
    core = importlib.import_module("scout.bughunt.bughunt_core")
    monkeypatch.setattr(core, "get_tracker", lambda: tracker)
    monkeypatch.setattr(core, "list_sessions", lambda: [
        {"session_id": "auto1", "project": "/repo-auto", "status": "open", "scope": "auto"}])
    monkeypatch.setattr(core, "load_session", lambda sid: auto)
    monkeypatch.setattr(core, "save_session", lambda s: saved.append(s) or s.session_id)

    result = json.dumps({"findings": {"cmd": [{
        "rule": "SQL_INJECTION", "severity": "HIGH", "title": "SQLi",
        "file": "/repo/a.py", "line": 3, "description": "x"}]}})
    bughunt_hooks._auto_create_findings_from_security(result, {"path": "/repo-auto"})

    assert len(auto.findings) == 1
    assert "auto: analysis(op=security)" in auto.findings[0].notes
    assert tracker.started == []


# ---------------------------------------------------------------------------
# S3-03: None ist ein Ausfall
# ---------------------------------------------------------------------------


def test_none_result_counts_as_error(monkeypatch):
    monkeypatch.setattr(analysis_base, "_run_tool", lambda name, **kw: None)
    results = analysis_base._parallel_dispatch(
        [{"key": "k1", "name": "code_symbols", "kwargs": {}}], timeout=2)

    assert "k1_error" in results
    assert "kein Host-Ergebnis" in results["k1_error"]
    assert "k1" not in results


# ---------------------------------------------------------------------------
# S3-07: Persistenz-Ausfall warnen
# ---------------------------------------------------------------------------


def test_session_end_warns_on_failed_persist(monkeypatch):
    warnings = []

    monkeypatch.setattr(memory_mod, "backend", lambda: "fts5")
    monkeypatch.setattr(memory_mod, "_open_store", lambda: object())
    monkeypatch.setattr(memory_mod, "_close_store", lambda store: None)
    monkeypatch.setattr(memory_mod, "persist_analysis", lambda store=None: True)
    monkeypatch.setattr(memory_mod, "persist_bughunt", lambda store=None, session=None: False)
    monkeypatch.setattr(memory_mod, "persist_research", lambda store=None: True)
    monkeypatch.setattr(memory_mod, "_warn_once", lambda msg: warnings.append(msg))
    monkeypatch.setattr(memory_mod, "_get_analysis_session", lambda: None)
    monkeypatch.setattr(memory_mod, "_reset_analysis_session", lambda: None)

    memory_mod.on_session_end()

    assert any("bughunt-Persistenz fehlgeschlagen" in w for w in warnings), warnings


# ---------------------------------------------------------------------------
# S3-08: Intent an Wortanfaengen
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("message", [
    "das ist stabil",          # 'table' in 'stable'
    "portable setup",          # 'table' in 'portable'
    "Capital Budget",          # 'api' in 'Capital'
])
def test_no_intent_from_word_interior(message):
    assert intent_mod._detect_intent(message) is None, message


def test_suche_does_not_match_inside_untersuche():
    """'suche' ist ein research-Keyword, 'untersuch' ein code-Stamm."""
    assert intent_mod._detect_intent("bitte untersuche das") == "code"


def test_word_start_stem_still_matches():
    # 'analysier' ist ein Stamm und soll am Wortanfang weiter greifen.
    assert intent_mod._detect_intent("analysiere bitte den code") == "code"
    assert intent_mod._detect_intent("recherchiere zu cannabis") == "research"


# ---------------------------------------------------------------------------
# S3-09: expanduser-Fehler
# ---------------------------------------------------------------------------


def test_expand_unknown_user_does_not_raise():
    path = paths_mod._expand("~gibtsnicht12345xyz/data")
    assert str(path).startswith("~gibtsnicht12345xyz")


def test_resolve_data_root_with_bad_env(monkeypatch):
    monkeypatch.setenv("SCOUT_DATA_DIR", "~gibtsnicht12345xyz/data")
    root = paths_mod.resolve_data_root()
    assert root  # kein RuntimeError, irgendein Pfad
