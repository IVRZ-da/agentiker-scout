"""R8-Nachbesserungen aus dem Review (F5).

Deckt die zwei Must-fix-Faelle (R8-15 Schwelle, R8-10 Projektname) und die
Nits ab, die im Review als halb gefixt gemeldet wurden (R8-04 Save-Huelle,
R8-01 `pattern` ohne `category`).
"""

from __future__ import annotations

import json
from pathlib import Path

from scout import namespaces
from scout.bughunt import bughunt_hooks
from scout.bughunt.bughunt_fix import _absolute_target, _outside_project
from scout.research.orchestrator import Page, _min_overlap, _terms, extract_findings
from scout.shared import tool_registry

PLUGIN_ROOT = Path(__file__).resolve().parents[1]


def _tools(domain):
    return tool_registry.collect((domain,))


def _spec(domain, resolve=None):
    return namespaces.build_dispatcher(domain, _tools(domain), resolve or (lambda t: None))


def _call(spec, args=None, **kwargs):
    return json.loads(spec["handler"](args, **kwargs))


# --------------------------------------------------------------- R8-15
NOISE = "Der Speicherverbrauch einer Anwendung laesst sich mit Profilern messen. " * 6
REAL = """Hierarchical navigable small world (HNSW) is a graph-based index structure used for approximate nearest neighbour search.
The HNSW index memory usage grows linearly with the number of vectors and the chosen M parameter.
IVF indexes partition the vector space into clusters, which reduces memory consumption compared with HNSW but lowers recall.
A comparison of HNSW and IVF shows that HNSW offers better recall at the same query latency.
Memory profiling of the index shows that the graph layer dominates the memory footprint in HNSW deployments.
"""


def test_r8_15_long_query_keeps_real_findings():
    """Eine normale Frage (8+ Woerter) darf eine relevante Seite nicht leeren."""
    query = "Vergleich HNSW Index gegen IVF Speicherverbrauch 2026"
    findings = extract_findings(Page(url="u", title="t", content=REAL), query)
    assert len(findings) >= 3, [f.text[:60] for f in findings]


def test_r8_15_single_keyword_is_no_finding():
    """Die Rauschseite (ein zufaelliges Stichwort) bleibt ohne Fundstelle."""
    query = "Vergleich HNSW Index gegen IVF Speicherverbrauch 2026"
    assert extract_findings(Page(url="u", title="t", content=NOISE), query) == []


def test_r8_15_threshold_is_absolute_not_ratio():
    """Die Schwelle haengt nicht mehr an der Laenge der Frage."""
    short = _min_overlap(_terms("hnsw ivf"))
    long = _min_overlap(_terms("Vergleich HNSW Index gegen IVF Speicherverbrauch 2026 Latenz Recall"))
    assert short == 2 and long == 2
    single = _min_overlap(_terms("hnsw"))
    assert single == 1


def test_r8_15_filler_words_do_not_inflate_the_query():
    terms = _terms("Wie verhaelt sich der Speicherverbrauch von HNSW gegenueber IVF fuer mehr Nutzer")
    assert "speicherverbrauch" in terms
    assert not ({"wie", "sich", "mehr", "fuer"} & terms), terms


# --------------------------------------------------------------- R8-10
def test_r8_10_project_name_does_not_invent_a_path():
    """`project` als Name darf den Verify-Pfad nicht unter den Namen haengen."""
    target = _absolute_target("src/x.py", "ivory-green")
    assert "ivory-green" not in target
    assert target.endswith("src/x.py")


def test_r8_10_real_root_still_resolves():
    target = _absolute_target("src/x.py", str(PLUGIN_ROOT))
    assert target == str((PLUGIN_ROOT / "src/x.py").resolve())


def test_r8_10_outside_check_matches_the_same_rule():
    assert _outside_project("src/x.py", "ivory-green") is False
    assert _outside_project("../../etc/passwd", str(PLUGIN_ROOT)) is True


# --------------------------------------------------------------- R8-04
def test_r8_04_failed_record_status_is_not_a_tool_error():
    """Ein erfolgreicher Save mit Datenstatus `failed` ist kein Werkzeugfehler."""
    payload = json.dumps({"status": "ok", "ok": True, "research_id": "x",
                          "record_status": "failed"})
    assert bughunt_hooks._is_error_result(payload) is False


def test_r8_04_wrapper_survives_a_status_in_the_payload():
    from importlib import util
    spec = util.spec_from_file_location("scout_fmt_real", PLUGIN_ROOT / "_fmt.py")
    mod = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = json.loads(mod.fmt_ok({"research_id": "r1", "status": "failed"}))
    assert out["ok"] is True
    assert bughunt_hooks._is_error_result(json.dumps(out)) is False


def test_r8_04_not_found_is_an_error():
    assert bughunt_hooks._is_error_result(json.dumps({"status": "not_found"})) is True


def test_r8_04_non_bool_ok_does_not_short_circuit():
    assert bughunt_hooks._is_error_result(json.dumps({"ok": 0, "status": "error"})) is True


# --------------------------------------------------------------- R8-01
def test_r8_01_pattern_category_is_advertised():
    """`bug_hunt_pattern(action="list", category=…)` wird vom Handler gelesen."""
    import importlib

    def resolve(tool):
        try:
            return getattr(importlib.import_module(tool.handler_module), tool.handler_name)
        except Exception:
            return None

    spec = _spec("bughunt", resolve)
    result = _call(spec, {"op": "pattern", "action": "list", "category": "security"})
    assert "gehoert zu op=" not in json.dumps(result), result
    assert result.get("status") != "error", result


# --------------------------------------------------------------- R8-09
def test_r8_09_error_text_names_a_viable_way_out():
    """Die Meldung darf auf keinen Fall eine nicht vorhandene Op versprechen."""
    import inspect

    from scout.bughunt.core import persistence as P
    src = inspect.getsource(P.save_session)
    assert "SessionUnreadableError" in src
    text = Path(P.__file__).read_text(encoding="utf-8")
    start = text.find("ist aber unlesbar")
    assert start > 0
    message = text[start:start + 400]
    assert "Datei" in message and ("loeschen" in message or "entfernen" in message)
