"""analysis_core — Kernlogik des Analyse-Plugins.

Funktionen:
  - track_tool_call: post_tool_call — trackt relevante Tool-Calls
  - persist_analysis_session: on_session_end — persistiert im fts5-memory

Der pre_llm_call-Hook lebt zentral in shared/intent.py (ein Hook pro Plugin).

Importiert Sub-Module:
  - intent_helpers: Keywords + Intent-Detection + File-Refs + Recommendations
  - analysis_session: AnalysisSession + Session-State
  - analysis_profiles: Profile + Subagent-Steering + Patching
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from scout.analysis.intent_helpers import (
    ANALYSIS_TOOLS,
    _build_tool_recommendations,  # noqa: F401  Re-Export fuer Tests/analysis_tools
    _detect_intent,  # noqa: F401  Re-Export fuer Tests
    _extract_file_refs,  # noqa: F401  Re-Export fuer Tests
    _is_analysis_query,  # noqa: F401  Re-Export fuer Tests
    _query_analysis_history,  # noqa: F401  Re-Export fuer Tests
)

from .analysis_session import (
    AnalysisSession,
    _analysis_session,
)

logger = logging.getLogger("analysis")


# ---------------------------------------------------------------------------
# Helper: Tool-Ergebnis parsen
# ---------------------------------------------------------------------------

def _parse_result(result: Any) -> Optional[dict]:
    """Parse tool result sicher in ein Dict.

    Unterstützt:
    - bereits ein dict → direkt zurück
    - JSON-String → json.loads
    - Fehler → None (mit Warning-Log)
    """
    if isinstance(result, dict):
        return result
    if isinstance(result, str):
        try:
            return json.loads(result)
        except (json.JSONDecodeError, ValueError) as e:
            logger.debug("_parse_result: JSON parse error: %s (first 100 chars: %s)",
                         e, result[:100])
            return None
    logger.debug("_parse_result: unexpected type %s", type(result).__name__)
    return None


# ---------------------------------------------------------------------------
# Findings-Aggregation (post_tool_call)
# ---------------------------------------------------------------------------

def _summarize_args(args: dict) -> str:
    """Erzeugt eine kurze Zusammenfassung der Tool-Argumente."""
    parts = []
    for key in ("path", "query", "sql", "url", "pattern", "symbol", "name"):
        value = args.get(key)
        if value:
            if isinstance(value, str) and len(value) > 80:
                value = value[:77] + "..."
            parts.append(f"{key}={value}")
    return ", ".join(parts[:3])  # max 3 args


def _aggregate_findings(tool_name: str, args: dict, result: Any) -> None:
    """Aggregiert Findings aus Tool-Ergebnissen."""
    try:
        parsed = _parse_result(result)

        if tool_name == "code_cycle_detector" and isinstance(parsed, dict):
            cycles = parsed.get("cycles", [])
            if cycles:
                _analysis_session.findings["cycles"] = len(cycles)
                _analysis_session.findings["cycle_details"] = cycles[:5]

        elif tool_name == "code_unused_finder" and isinstance(parsed, dict):
            unused = parsed.get("unused_imports", []) or parsed.get("unused_functions", [])
            if unused:
                _analysis_session.findings["unused_count"] = len(unused)

        elif tool_name == "code_complexity" and isinstance(parsed, list):
            hotspots = [f for f in parsed if isinstance(f, dict) and f.get("complexity", 0) > 15]
            if hotspots:
                _analysis_session.findings["complexity_hotspots"] = len(hotspots)
            elif isinstance(parsed, dict):
                if parsed.get("complexity", 0) > 15:
                    _analysis_session.findings["complexity_hotspots"] = 1

        elif tool_name == "code_diagnostics" and isinstance(parsed, dict):
            errs = parsed.get("errors", 0) or parsed.get("diagnostic_count", 0)
            if errs:
                _analysis_session.findings["diagnostic_errors"] = errs

        elif tool_name in ("code_blast_radius", "code_impact") and isinstance(parsed, dict):
            impacted = parsed.get("affected_files", []) or parsed.get("references", [])
            if impacted:
                _analysis_session.findings["blast_radius"] = len(impacted)

    except Exception as e:
        logger.warning("findings aggregation error for %s: %s", tool_name, e)


# ---------------------------------------------------------------------------
# Hooks
# ---------------------------------------------------------------------------
# Der pre_llm_call-Hook lebt zentral in shared/intent.py (ein Hook pro Plugin).
# Die fruehere, nie registrierte Duplikat-Logik hier wurde entfernt.


# Tools, die eine Analyse-Session beginnen. Bewusst NICHT web_search/
# fts5_memory_search: sonst startet jede Recherche eine Analyse-Session.
_SESSION_TRIGGERS = ("analysis_", "code_")
# DB-Tools aus ANALYSIS_TOOLS begannen vorher keine Session (Intent "db" war
# ueber den Auto-Start unerreichbar).
_SESSION_TRIGGER_TOOLS = frozenset({
    "execute_sql", "get_object_details", "analyze_db_health",
    "list_schemas", "list_objects", "explain_query",
})


def _starts_session(tool_name: str) -> bool:
    return tool_name.startswith(_SESSION_TRIGGERS) or tool_name in _SESSION_TRIGGER_TOOLS


def _start_session_if_needed(tool_name: str, args: Any) -> None:
    """A1: Die Session begann produktiv nie — ``start()`` hatte keinen Aufrufer.

    Vorher stieg ``track_tool_call`` wegen ``if not active: return`` sofort aus,
    die Domain schrieb beim Session-Ende deshalb nie etwas.
    """
    if _analysis_session.active or not _starts_session(tool_name):
        return
    intent = "code"
    if tool_name in _SESSION_TRIGGER_TOOLS:
        intent = "db"
    elif "performance" in tool_name or "hot_path" in tool_name:
        intent = "performance"
    elif "security" in tool_name:
        intent = "security"
    elif "deadcode" in tool_name or "unused" in tool_name:
        intent = "deadcode"
    query = ""
    if isinstance(args, dict):
        query = str(args.get("path") or args.get("query") or args.get("pattern") or "")
    _analysis_session.start(intent=intent, query=query)
    logger.debug("analysis session auto-started by %s", tool_name)


def track_tool_call(**kwargs: Any) -> None:
    """post_tool_call hook: Trackt relevante Tool-Calls während einer Analyse."""
    tool_name = kwargs.get("tool_name", "")
    if not tool_name:
        return

    _start_session_if_needed(tool_name, kwargs.get("args"))

    if not _analysis_session.active:
        return

    if tool_name not in ANALYSIS_TOOLS:
        return

    args = kwargs.get("args", {})
    result = kwargs.get("result", "")
    duration_ms = kwargs.get("duration_ms", 0)
    status = kwargs.get("status", "ok")

    _analysis_session.add_tool_call(tool_name, _summarize_args(args), duration_ms, status)

    for key in ("path",):
        value = args.get(key)
        if isinstance(value, str):
            _analysis_session.add_file(value)

    _aggregate_findings(tool_name, args, result)

    logger.debug(
        "tracked tool call: %s (duration=%dms, status=%s)",
        tool_name, duration_ms, status,
    )


# ---------------------------------------------------------------------------
# on_session_end — fts5-memory-Persistenz
# ---------------------------------------------------------------------------

def _build_analysis_summary(session: AnalysisSession) -> str:
    """Erzeugt eine menschenlesbare Zusammenfassung der Analyse."""
    parts = []
    parts.append(f"Analyse ({session.intent})")
    parts.append(f"Tools verwendet: {len(session.tools_used)}")

    if session.files_analyzed:
        parts.append(f"Dateien: {len(session.files_analyzed)}")

    findings = session.findings
    if findings:
        parts.append("Ergebnisse:")
        for key, value in findings.items():
            parts.append(f"  - {key}: {value}")

    if session.tools_used:
        total_duration = sum(t.get("duration_ms", 0) for t in session.tools_used)
        parts.append(f"Gesamtdauer: {total_duration}ms")

    return " | ".join(parts)


def persist_analysis_session(**kwargs: Any) -> None:
    """Session-Ende-Handler.

    Delegiert an ``scout.shared.memory``: ein zweiter Handler mit eigenem
    Payload im selben Scope wuerde pro Session divergierende Eintraege
    erzeugen. Bleibt fuer Rueckwaertskompatibilitaet erhalten.
    """
    if not _analysis_session.active:
        return

    try:
        from scout.shared.memory import persist_analysis

        persist_analysis()
        logger.debug(
            "analysis persist: tools=%d files=%d findings=%s",
            len(_analysis_session.tools_used),
            len(_analysis_session.files_analyzed),
            _analysis_session.findings,
        )
    except Exception as e:
        logger.warning(
            "analysis-plugin: persist_analysis_session error: %s", e,
        )
    finally:
        _analysis_session.reset()
# ---------------------------------------------------------------------------
# Re-export from analysis_profiles for backward compatibility
# Tests and external code rely on these being accessible via analysis_core
# ---------------------------------------------------------------------------
from scout.analysis.analysis_profiles import (  # noqa: E402,F401 — re-export backward compat
    ANALYSIS_PROFILES,  # noqa: F401
    get_active_analysis_profile,  # noqa: F401
    get_profile_tools,  # noqa: F401
    inject_subagent_steering,  # noqa: F401
)
