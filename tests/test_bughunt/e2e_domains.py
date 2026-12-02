"""Frischprozess-E2E fuer die Domain-Persistenz (A1/A2/A3 + Turn-Semantik).

Wird von ``tests/test_memory_persist.py::test_domains_persist_end_to_end``
gestartet — nicht von pytest gesammelt (kein ``test_``-Praefix).

Beweist die Nahtstellen, die vorher niemand getestet hat:
  A1  analysis: ein Analyse-Tool-Call startet die Session, Session-Ende schreibt;
      DB-Tools und die modernen Dispatcher eingeschlossen.
  A2  research: Tracker unter SCOUT_DATA_DIR, Query aus dem Plan, sources_count,
      Status partial/complete.
  A3  Hooks: ``_register_hooks`` verdrahtet analysis/bughunt/research und haengt
      die Persistenz an ``on_session_finalize`` (nicht an das Turn-Ende!).
  A4  research_start -> Turn-Ende loescht den Plan NICHT.

Exit 0 = alle Checks gruen.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DATA = Path(os.environ["SCOUT_DATA_DIR"])
DATA.mkdir(parents=True, exist_ok=True)
os.environ["SCOUT_MEMORY_BACKEND"] = "fts5"

from fts5_memory.store import Store  # noqa: E402

import scout  # noqa: E402
from scout.analysis import analysis_core  # noqa: E402
from scout.shared import memory  # noqa: E402

failures: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if not cond:
        failures.append(f"{name} [{detail}]")


# ── A1: analysis ──────────────────────────────────────────────────────────
analysis_core._analysis_session.reset()
check("A1 vorher keine aktive Session", memory._get_analysis_session() is None)

analysis_core.track_tool_call(
    tool_name="code_symbols", args={"path": "app/main.py"}, result="", duration_ms=12)

sess = memory._get_analysis_session()
check("A1 Session nach Tool-Call aktiv", sess is not None)
check("A1 Tools gezaehlt", bool(sess and sess.get("tools_used") == 1), str(sess))

# DB-Tools muessen ebenfalls eine Session starten (Intent "db").
analysis_core._analysis_session.reset()
analysis_core.track_tool_call(tool_name="execute_sql", args={"sql": "select 1"}, result="")
check("A1 DB-Tool startet Session",
      analysis_core._analysis_session.active
      and analysis_core._analysis_session.intent == "db")

# Moderne Dispatcher muessen gezaehlt werden (sonst 0-Tool-Session).
analysis_core._analysis_session.reset()
analysis_core.track_tool_call(tool_name="code_lsp", args={"op": "diagnostics"}, result="")
check("A1 code_lsp wird gezaehlt",
      len(analysis_core._analysis_session.tools_used) == 1,
      str(analysis_core._analysis_session.tools_used))

db = DATA / "analysis.db"
check("A1 persist_analysis schreibt", memory.persist_analysis(store=Store(db_path=db)) is True)
rows = Store(db_path=db).search("analysis", limit=10, scope="analysis")
check("A1 genau 1 Zeile in scope=analysis", len(rows) == 1, f"{len(rows)}")

# ── A2: research ─────────────────────────────────────────────────────────
from scout.research import research_core  # noqa: E402
from scout.research import research_hooks as rh  # noqa: E402
from scout.shared import paths  # noqa: E402

rid = "rid-r2e2e"
rh.reset_tracker(rid)
check("A2 Tracker liegt unter SCOUT_DATA_DIR",
      research_core.TRACKER_PATH == paths.RESEARCH_TRACKER_FILE
      and str(research_core.TRACKER_PATH).startswith(str(DATA)),
      str(research_core.TRACKER_PATH))
check("A2 Tracker existiert", research_core.TRACKER_PATH.is_file())

paths.PLANS_DIR.mkdir(parents=True, exist_ok=True)
plan_file = paths.PLANS_DIR / f"{rid}.json"
plan_file.write_text('{"query": "CBN Rechtslage Oesterreich"}', encoding="utf-8")

active = research_core.get_active_research()
check("A2 aktive Research gefunden", bool(active))
check("A2 query aus dem Plan",
      bool(active) and active.get("query") == "CBN Rechtslage Oesterreich")
check("A2 Status partial vor research_save",
      bool(active) and active.get("status") == "partial",
      str(active.get("status") if active else None))

rh.on_post_tool_call(tool_name="mcp_firecrawl_firecrawl_search",
                     args={"query": "x"}, result="{}")
active = research_core.get_active_research()
check("A2 sources_count zaehlt Firecrawl-Calls",
      bool(active) and active.get("sources_count") == 1,
      str(active.get("sources_count") if active else None))

db2 = DATA / "research.db"
check("A2 persist_research schreibt", memory.persist_research(store=Store(db_path=db2)) is True)
rows = Store(db_path=db2).search("CBN", limit=10, scope="research")
check("A2 genau 1 Zeile in scope=research", len(rows) == 1, f"{len(rows)}")
check("A2 Zeile nennt die Query", bool(rows) and "CBN Rechtslage" in rows[0]["content"])


# ── A3: Hooks ────────────────────────────────────────────────────────────
class FakeCtx:
    def __init__(self):
        self.hooks: dict[str, list] = {}

    def register_hook(self, name, fn):
        self.hooks.setdefault(name, []).append(fn)


ctx = FakeCtx()
scout._register_hooks(ctx)
post = ctx.hooks.get("post_tool_call", [])
end = ctx.hooks.get("on_session_end", [])
fin = ctx.hooks.get("on_session_finalize", [])
modules = " ".join(getattr(f, "__module__", "") for f in post)
check("A3 analysis-Tracking registriert", "analysis_core" in modules, modules[:120])
check("A3 bughunt-Hook registriert", "bughunt_hooks" in modules)
check("A3 research-post_tool_call registriert", rh.on_post_tool_call in post)

# Turn-Semantik: on_session_end feuert pro Turn — die Persistenz darf dort NICHT
# haengen, sonst loescht jede offene Recherche nach dem ersten Turn ihren Plan.
check("A3 memory-Persistenz auf on_session_finalize",
      memory.on_session_end in fin and memory.on_session_end not in end)
check("A3 research-Partial-Save auf on_session_finalize",
      rh.on_session_end in fin and rh.on_session_end not in end)

# ── A4: Turn-Ende loescht den Plan nicht ─────────────────────────────────
check("A4 Plan existiert vor dem Finalize", plan_file.is_file())
# Der Turn-Hook (on_session_end) wird hier absichtlich NICHT gerufen — der Host
# tut es, und genau das war der Fehler. Stattdessen das echte Session-Ende:
rh.on_session_end()
check("A4 Finalize loescht den Plan", not plan_file.is_file())
check("A4 Tracker nach Finalize leer", research_core.get_active_research() is None)

partial = paths.RESULTS_DIR / f"{rid}.json"
check("A4 Partial-Ergebnis geschrieben", partial.is_file())
if partial.is_file():
    check("A4 Partial-Status steht in der Datei",
          json.loads(partial.read_text(encoding="utf-8")).get("status") == "partial")

if failures:
    print("FAIL:")  # noqa: T201 — E2E-Skript, Ausgabe ist der Vertrag
    for f in failures:
        print("  -", f)  # noqa: T201
    sys.exit(1)
print("PASS: alle Domain-Nahtstellen gruen")  # noqa: T201
