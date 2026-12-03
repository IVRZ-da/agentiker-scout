"""
Hooks für das Deep Research Plugin.

pre_llm_call: Injiziert relevante Research-Ergebnisse in den Context vor jedem LLM-Call.
post_tool_call: Trackt Firecrawl-Tool-Aufrufe für Research-Fortschritt.
on_session_end: Automatische Memory-Persistenz bei Session-Ende.
"""

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from scout.shared import paths as _paths

PLUGIN_DIR = Path(__file__).parent
RESULTS_DIR = _paths.RESULTS_DIR
PLANS_DIR = _paths.PLANS_DIR
TRACKER_PATH = _paths.RESEARCH_TRACKER_FILE

logger = logging.getLogger(__name__)

# In-Memory Tracking-Store (lebt pro Session, mit Disk-Persistenz)
_tool_call_tracker = {
    "firecrawl_calls": [],
    "research_started": None,
    "research_saved": False,
}

#: Nur diese Schluessel gehoeren auf die Platte (R8-D-17).
#: ``_auto_synth_triggered`` ist Laufzeit-Status der laufenden Session: der Wert
#: ueberlebte bisher jeden ``reset_tracker`` (er stand in der Datei und wurde
#: beim naechsten Start wieder geladen) und meldete fuer die *naechste*
#: Recherche "Auto-Synthese ausgeloest", obwohl dort nichts passiert war.
PERSISTED_TRACKER_KEYS = ("firecrawl_calls", "research_started", "research_saved")


def _atomic_write_json(path: Path, data: dict) -> None:
    """Atomar schreiben — gemeinsamer Helper aus ``tools/base.py`` (R7-22).

    Hier stand ``TRACKER_PATH.write_text``: 4000 Writes erzeugten 6967 leere
    oder halbe Reads, weil jeder nebenlaeufige Leser die truncatete Datei sah.
    R5-21 hatte den Fix nur in ``base.py`` eingebaut, der Hook schrieb weiter
    direkt. Der Import ist lokal, damit dieses Modul nicht schon beim Laden die
    komplette Tool-Schicht (und deren ``ensure_dirs``) mitzieht.
    """
    from scout.research.tools.base import _write_json
    _write_json(path, data)


def _save_tracker():
    """Speichert den Tracker auf Disk für Session-übergreifende Persistenz.

    Nur ``PERSISTED_TRACKER_KEYS`` (R8-D-17): Laufzeit-Flags wie
    ``_auto_synth_triggered`` gehoeren nicht in eine Datei, die beim naechsten
    Import wieder eingelesen wird.
    """
    try:
        payload = {
            key: _tool_call_tracker[key]
            for key in PERSISTED_TRACKER_KEYS
            if key in _tool_call_tracker
        }
        _atomic_write_json(TRACKER_PATH, payload)
    except (OSError, ImportError) as e:
        logger.debug("Tracker save failed: %s", e)


def _load_tracker():
    """Lädt den Tracker von Disk (falls vorhanden)."""
    if TRACKER_PATH.exists():
        try:
            data = json.loads(TRACKER_PATH.read_text())
            if isinstance(data, dict):
                # R8-D-17: Alt-Dateien enthalten ``_auto_synth_triggered``.
                # Was nicht persistiert wird, wird auch nicht geladen.
                _tool_call_tracker.update({
                    key: value
                    for key, value in data.items()
                    if key in PERSISTED_TRACKER_KEYS
                })
        except (json.JSONDecodeError, OSError) as e:
            logger.debug("Tracker load failed: %s", e)

# Lade gespeicherten Tracker von Disk (Session-übergreifend)
_load_tracker()


# ---------------------------------------------------------------------------
# pre_llm_call
# ---------------------------------------------------------------------------

def on_pre_llm_call(**kwargs) -> str | None:
    """
    Vor jedem LLM-Call: Injiziert relevante Research-Ergebnisse.

    Durchsucht gespeicherte Ergebnisse nach Keyword-Überlappung mit
    der aktuellen User-Nachricht. Zeigt auch Tracking-Status an.
    """
    try:
        from scout.shared.registry import registry  # noqa: F401
    except ImportError:
        return None

    memory_ok = _memory_available()

    # Alle gespeicherten Ergebnisse laden
    results = _load_all_results()
    user_input = _get_user_input(**kwargs)
    context_parts = []

    # Research-Tracking-Status (wenn research gestartet wurde)
    if _tool_call_tracker["research_started"]:
        rid = _tool_call_tracker["research_started"]
        fc_count = len(_tool_call_tracker["firecrawl_calls"])
        saved = _tool_call_tracker["research_saved"]
        auto_synth = _tool_call_tracker.get("_auto_synth_triggered", False)

        if saved:
            status = "✅ gespeichert"
            if auto_synth:
                status += " · 🧠 Auto-Synthese ausgelöst"
            context_parts.append(
                f"📋 **Aktive Research-Session:** `{rid}` — {status}"
            )
        else:
            # Fortschrittsbalken
            progress = min(fc_count * 20, 95) if fc_count > 0 else 5
            bar_len = 20
            filled = max(1, int(progress / 100 * bar_len))
            bar = "█" * filled + "░" * (bar_len - filled)
            context_parts.append(
                f"📋 **Aktive Research-Session:** `{rid}`\n"
                f"   🔄 Status: läuft ({fc_count} Firecrawl-Calls)\n"
                f"   📊 Fortschritt: |{bar}| {progress}%\n"
                f"   💡 Nächster Schritt: firecrawl_search/scrape → research_save"
            )
        if not saved and fc_count == 0:
            context_parts.append(
            "   ⚠️ Noch keine Firecrawl-Tools aufgerufen. "
            "Führe die Recherche durch: firecrawl_search, firecrawl_scrape, ..."
        )

    # Stale-Data Warning: Wenn über 80 Results, als Banner anzeigen
    if len(results) > 80:
        context_parts.append(
            f"⚠️ **Datenmüll:** {len(results)} alte Recherche-Ergebnisse gespeichert. "
            f"Der nächste research_save löscht automatisch die ältesten (>100)."
        )

    # Relevante Ergebnisse aus lokalen JSONs
    relevant = _find_relevant(user_input, results, max_results=3) if user_input else []
    if relevant:
        context_parts.append("📚 **Gespeicherte Recherche-Ergebnisse (deep-research Plugin):**")
        for r in relevant:
            context_parts.append(f"  • **{r['query']}** ({r['status']}, {r['sources_count']} Quellen)")
            if r.get("summary"):
                context_parts.append(f"    → {r['summary'][:200]}...")
            context_parts.append(f"    → ID: `{r['id']}`")

    if memory_ok:
        context_parts.append(
            "💡 *Alle Research-Ergebnisse liegen auch im lokalen fts5-memory: "
            "`fts5_memory_search(query=..., scope='research')`.*"
        )

    if not context_parts:
        return None

    return "\n".join(context_parts)


# ---------------------------------------------------------------------------
# post_tool_call
# ---------------------------------------------------------------------------

# Firecrawl-Tool-Namen kommen in drei Schreibweisen: Legacy-MCP-Praefix
# (``mcp_firecrawl_*``), Host-Namespace (``mcp__firecrawl__*``) und bar
# (``firecrawl_*``). R5-07: nur die erste Form wurde gezaehlt, der
# Fortschritt blieb bei 0 ("0 Firecrawl-Tool-Calls getrackt").
_FIRECRAWL_PREFIXES = ("mcp_firecrawl_", "mcp__firecrawl__", "firecrawl_")


def _is_firecrawl_tool(tool_name: str) -> bool:
    return any(tool_name.startswith(p) for p in _FIRECRAWL_PREFIXES)


#: Praefixe, unter denen der Host die drei Dispatcher ausliefert.
_DISPATCHER_PREFIXES = ("mcp__scout__", "mcp_scout_", "scout_")
#: Dispatcher-Domaene Research + die Ops, die ein Save sind (Kurz- und Langname).
_RESEARCH_DISPATCHERS = ("research", "deep_research")
_SAVE_OPS = frozenset({"save", "research_save"})


def _is_research_save_call(tool_name: str, kwargs: dict) -> bool:
    """True bei ``research_save`` — direkt *oder* via Dispatcher (R7-23).

    Seit 0.6.28 laeuft alles ueber ``research(op="save")``; der Hook kannte nur
    den literalen Legacy-Namen ``research_save``. Der Tracker blieb deshalb
    nach jedem echten Save auf ``research_saved=False`` und das Session-Ende
    schrieb ein leeres "partial"-Ergebnis ueber die fertige Recherche.

    Die ``op``-Aufloesung kommt aus ``shared/usage._op_of`` — dieselbe Stelle,
    die auch die Nutzungsmessung liest (``args``/``arguments``/``tool_args``,
    dict oder JSON-String).
    """
    from scout.shared.usage import _op_of

    name = str(tool_name or "")
    for prefix in _DISPATCHER_PREFIXES:
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    if name == "research_save":
        return True
    op = _op_of(kwargs)
    return name in _RESEARCH_DISPATCHERS and op in _SAVE_OPS


def _is_error_result(result) -> bool:
    """True nur fuer echte Fehlerantworten (D-01).

    Der Hook schloss bisher allein aus Tool-Name und ``op`` auf Erfolg; das
    Result wurde gelesen und verworfen. Ein mit ``{"error": ...}`` beendeter
    Save setzte damit ``research_saved=True`` und die ``partial``-Sicherung am
    Session-Ende fiel aus. Gleiche Semantik wie
    ``bughunt_hooks._is_error_result``: bekannter Status entscheidet, sonst das
    ``error``-Feld; nicht parsebare Results gelten als Erfolg (Legacy-Hosts
    liefern teils freie Strings).
    """
    if isinstance(result, dict):
        data = result
    elif isinstance(result, str) and result.strip():
        try:
            data = json.loads(result)
        except (json.JSONDecodeError, TypeError, ValueError):
            return False
    else:
        return False
    if not isinstance(data, dict):
        return False
    status = str(data.get("status", "")).strip().lower()
    if status in ("error", "failed", "failure"):
        return True
    if status in ("ok", "success", "completed", "done"):
        return False
    return bool(data.get("error"))


def on_post_tool_call(**kwargs) -> None:
    """
    Nach jedem Tool-Call: Trackt Firecrawl-Tools für Research-Fortschritt.

    Erkennt Aufrufe von firecrawl_search, firecrawl_scrape, firecrawl_agent
    und aggregiert sie im In-Memory-Tracker.
    """
    tool_name = kwargs.get("tool_name", "")
    result = kwargs.get("result", "")

    # research_save erkennen + Auto-Synthese anregen. R7-23: auch ueber den
    # Dispatcher (``research(op="save")``), nicht nur den Legacy-Namen.
    if _is_research_save_call(tool_name, kwargs) and _tool_call_tracker["research_started"]:
        # D-01: Nur ein erfolgreicher Save gilt als gespeichert. Bei Fehler
        # bleibt der Tracker stehen, damit ``on_session_end`` die
        # partial-Sicherung schreibt (der Hook ist die letzte Instanz davor).
        if _is_error_result(result):
            logger.debug(
                "research_save fehlgeschlagen — partial-Sicherung bleibt offen: %r",
                result,
            )
            return
        _tool_call_tracker["research_saved"] = True
        _save_tracker()

        # Auto-Synthese nur anregen, wenn das Memory-Backend da ist
        # (Nur als Hinweis — der Hook kann keine Tools direkt aufrufen)
        try:
            from scout.shared.memory import memory_available
            _tool_call_tracker["_auto_synth_triggered"] = bool(memory_available())
        except Exception:  # noqa: BLE001 - der Hook darf nie werfen
            _tool_call_tracker["_auto_synth_triggered"] = False
        return

    # Nur Firecrawl-Tools tracken (alle drei Namensformen, R5-07)
    if not _is_firecrawl_tool(tool_name):
        return

    # Wenn research_started, tracke den Call
    if _tool_call_tracker["research_started"]:
        _tool_call_tracker["firecrawl_calls"].append({
            "tool": tool_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        _save_tracker()


# ---------------------------------------------------------------------------
# on_session_end
# ---------------------------------------------------------------------------

def on_session_end(**kwargs) -> None:
    """
    Bei Session-Ende: Automatische Memory-Persistenz.

    Falls research_start aufgerufen wurde aber research_save nicht,
    wird eine 'partial' Sicherung angelegt.
    """
    if not _tool_call_tracker["research_started"]:
        return

    if _tool_call_tracker["research_saved"]:
        return  # Wurde bereits gespeichert

    # Automatische Partial-Sicherung
    rid = _tool_call_tracker["research_started"]
    plan_path = PLANS_DIR / f"{rid}.json"
    if not plan_path.exists():
        return
    # R5-19: Existiert bereits ein gespeichertes Ergebnis, darf das Session-Ende
    # es nicht mit einem leeren "partial" ueberschreiben. Der Tracker kann
    # veraltet sein (z. B. research_save lief in einem anderen Prozess).
    result_path = RESULTS_DIR / f"{rid}.json"
    if result_path.exists():
        reset_tracker(None)
        return

    fc_count = len(_tool_call_tracker["firecrawl_calls"])
    try:
        plan = json.loads(plan_path.read_text())
    except (json.JSONDecodeError, OSError):
        return
    if not isinstance(plan, dict):
        return

    # Partial-Ergebnis schreiben
    partial = {
        "id": rid,
        "query": plan.get("query", ""),
        "depth": plan.get("depth", 0),
        "summary": f"Session beendet bevor research_save aufgerufen wurde. "
                   f"{fc_count} Firecrawl-Tool-Calls getrackt.",
        "findings": [],
        "sources": [],
        "tags": [],
        "status": "partial",
        "created_at": plan.get("created_at", ""),
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "_auto_saved": True,
    }
    # R7-22: nicht ``write_text`` — ein paralleler Leser sah die halbe Datei.
    _atomic_write_json(result_path, partial)
    if plan_path.exists():
        plan_path.unlink()

    # Tracker zurücksetzen — kein stale research mehr im pre_llm_call
    reset_tracker(None)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def reset_tracker(research_id: str | None = None) -> None:
    """Setzt den Tool-Call-Tracker zurück. Wird von research_start aufgerufen."""
    _tool_call_tracker["firecrawl_calls"] = []
    _tool_call_tracker["research_started"] = research_id
    _tool_call_tracker["research_saved"] = False
    # R8-D-17: der Auto-Synthese-Hinweis gehoert zur *beendeten* Recherche. Blieb
    # er stehen, zeigte ``on_pre_llm_call`` ihn auch fuer die naechste an.
    _tool_call_tracker.pop("_auto_synth_triggered", None)
    _save_tracker()


def _memory_available() -> bool:
    try:
        from scout.shared.memory import memory_available
        return memory_available()
    except Exception:
        return False


def _load_all_results() -> list[dict]:
    """Alle gespeicherten Ergebnisse (neueste zuerst), Liste-Felder normalisiert.

    R7-27: ``findings: null``/``sources: null`` in der Datei liess ``len()``
    hier mit TypeError sterben — der pre_llm_call-Hook brach dann jeden Turn ab.
    """
    if not RESULTS_DIR.exists():
        return []
    results = []
    try:
        from scout.research.tools.base import _normalize_result
    except ImportError:  # pragma: no cover - Plugin immer komplett installiert
        _normalize_result = lambda data: data  # noqa: E731
    for f in sorted(RESULTS_DIR.glob("*.json"), reverse=True):
        try:
            data = _normalize_result(json.loads(f.read_text()))
            if data:
                results.append({
                    "id": data.get("id", f.stem),
                    "query": data.get("query", ""),
                    "status": data.get("status", ""),
                    "summary": data.get("summary", ""),
                    "findings_count": len(data.get("findings") or []),
                    "sources_count": len(data.get("sources") or []),
                    "saved_at": data.get("saved_at", ""),
                })
        except (json.JSONDecodeError, OSError, TypeError) as e:
            logger.debug("result file read failed: %s", e)
            continue
    return results


def _get_user_input(**kwargs) -> str:
    for key in ("user_message", "message", "input", "text"):
        if key in kwargs and isinstance(kwargs[key], str):
            return kwargs[key]
    return ""


def _find_relevant(user_input: str, results: list[dict], max_results: int = 3) -> list[dict]:
    if not user_input or not results:
        return []

    stop_words = {"der", "die", "das", "ein", "eine", "ist", "sind", "war",
                  "wie", "was", "wer", "wann", "wo", "und", "oder", "aber",
                  "mit", "von", "für", "auf", "bei", "nach", "aus", "zu",
                  "den", "dem", "des", "the", "a", "an", "in", "to", "of",
                  "it", "is", "are", "was", "were", "be", "been", "being",
                  "have", "has", "had", "do", "does", "did", "will", "would",
                  "can", "could", "shall", "should", "may", "might", "i"}

    user_words = set(
        w.lower().strip(".,!?;:()[]{}'\"")
        for w in re.split(r'\s+', user_input)
        if len(w) > 2 and w.lower() not in stop_words
    )

    if not user_words:
        return results[:max_results]

    scored = []
    for r in results:
        search_text = f"{r['query']} {r['summary']}".lower()
        matches = sum(1 for w in user_words if w in search_text)
        if matches > 0:
            scored.append((matches, r))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [r for _, r in scored[:max_results]]
