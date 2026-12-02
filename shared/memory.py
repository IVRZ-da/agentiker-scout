"""Persistenz der Scout-Sessions in das lokale fts5-memory.

gate-allow-honcho: Dieses Modul dokumentiert, was es ersetzt.

Beim Session-Ende werden drei Zusammenfassungen geschrieben (analysis,
bughunt, research).

Warum der Weg ueber den direkten Import geht
--------------------------------------------
Das Vorgaengermodul holte seinen Handler per ``registry.get_entry(...)``.
Diese Registry kennt nur die **lokalen** Plugin-Tools; Host-Tools liegen
woanders. Der Handler war deshalb immer ``None`` und die Persistenz kehrte
still zurueck. Hier wird ``fts5_memory.store.Store`` direkt importiert;
schlaegt Import oder Oeffnen fehl, wird das **einmal pro Prozess als Warnung**
geloggt und die Persistenz faellt aus (kein Crash, kein stiller Erfolg).

Schalter: ``SCOUT_MEMORY_BACKEND`` = ``fts5`` (Default) oder ``off``.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger("scout.memory")

BACKEND_ENV = "SCOUT_MEMORY_BACKEND"
DEFAULT_BACKEND = "fts5"
VALID_BACKENDS = ("fts5", "off")

#: Domains, die beim Session-Ende persistiert werden.
DOMAINS = ("analysis", "bughunt", "research")

_warned: set[str] = set()


def _warn_once(message: str) -> None:
    """Einmal pro Prozess warnen — ein Fehlschlag pro Aufruf waere Rauschen."""
    if message in _warned:
        return
    _warned.add(message)
    logger.warning("scout.memory: %s", message)


def backend() -> str:
    """Aktiver Backend-Name. Unbekannte Werte werden gemeldet und als fts5 genutzt."""
    value = (os.environ.get(BACKEND_ENV) or DEFAULT_BACKEND).strip().lower()
    if not value:
        return DEFAULT_BACKEND
    if value not in VALID_BACKENDS:
        _warn_once(f"unbekannter {BACKEND_ENV}={value!r} — nutze {DEFAULT_BACKEND}")
        return DEFAULT_BACKEND
    return value


def _open_store(read_only: bool = False) -> Any:
    """Store-Instanz oder ``None``.

    Bewusst ohne ``registry.get_entry``: das war der Fehler, der die alte
    Persistenz lautlos abgeschaltet hat (Host-Tools sind dort nicht zu finden).
    """
    if backend() == "off":
        return None
    try:
        from fts5_memory.store import Store
    except Exception as exc:  # noqa: BLE001 - Plugin darf fehlen
        _warn_once(f"fts5_memory nicht importierbar: {exc}")
        return None
    try:
        return Store(read_only=True) if read_only else Store()
    except Exception as exc:  # noqa: BLE001 - DB gesperrt/kaputt
        _warn_once(f"Store nicht oeffenbar: {exc}")
        return None


def _close_store(store: Any) -> None:
    try:
        store.close()
    except Exception as exc:  # noqa: BLE001
        _warn_once(f"close fehlgeschlagen: {exc}")


def memory_available() -> bool:
    """True, wenn der Backend aktiv ist und ein Store (read-only) geoeffnet werden kann."""
    if backend() == "off":
        return False
    store = _open_store(read_only=True)
    if store is None:
        return False
    _close_store(store)
    return True


def memory_hint(scope: str) -> str:
    """Fertiger Hinweis fuer Antworten — nennt das fts5-Tool statt des Vorgaengers."""
    return (
        f"Volltextsuche ueber alle Scout-Ergebnisse: "
        f"fts5_memory_search(query=..., scope='{scope}'). "
        f"BM25-geordnet, mit Pfad/Zeile der Quelle."
    )


def _session_key(payload: dict) -> str:
    """Stabile Kennung fuer den Origin: Session-ID, sonst der Aufrufzeitpunkt.

    Ohne eigene Kennung landeten alle Analysis-/Research-Laeufe in einem
    gemeinsamen Origin; ``forget_origin`` haette dann die ganze Domain-Historie
    auf einmal geloescht.
    """
    for key in ("session_id", "research_id", "id"):
        value = str(payload.get(key) or "").strip()
        if value:
            return value[:80]
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")


def persist(domain: str, payload: dict, *, store: Any = None) -> bool:
    """Eine Zusammenfassung schreiben. True = neuer Eintrag angelegt.

    Der Payload enthaelt keinen Zeitstempel: erst dadurch greift die
    Idempotenz des Stores (Hash ueber den Inhalt); das Schreibdatum steht in
    der ``created_at``-Spalte.
    """
    if backend() == "off":
        return False
    own_store = store is None
    if own_store:
        store = _open_store()
    if store is None:
        _warn_once("kein fts5-Store verfuegbar — Persistenz faellt aus")
        return False

    content = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    origin = f"scout/{domain}/{_session_key(payload)}"
    try:
        written = store.add(content, source="memory", origin=origin, scope=domain)
    except Exception as exc:  # noqa: BLE001 - Persistenz darf nichts kippen
        _warn_once(f"add fuer {domain} fehlgeschlagen: {exc}")
        written = None
    finally:
        if own_store:
            _close_store(store)
    return written is not None


def search_memory(query: str, scope: str = "", limit: int = 6) -> list[dict]:
    """Volltextsuche im Store (leere Liste, wenn kein Backend verfuegbar)."""
    if backend() == "off":
        return []
    store = _open_store()
    if store is None:
        return []
    try:
        return store.search(query, limit=limit, scope=scope) or []
    except Exception as exc:  # noqa: BLE001
        logger.debug("scout.memory: search fehlgeschlagen: %s", exc)
        return []
    finally:
        _close_store(store)


# ---------------------------------------------------------------------------
# Aktive Sessions einsammeln (Semantik aus dem Vorgaengermodul uebernommen)
# ---------------------------------------------------------------------------

def _get_analysis_session() -> Optional[dict]:
    """Aktive Analyse-Session.

    ``analysis_session`` exportiert das Objekt ``_analysis_session`` (nicht
    ``_active_session``) — der frueher importierte Name existierte nie, der
    ImportError wurde verschluckt und die Persistenz war ein stiller No-Op.
    """
    try:
        from scout.analysis.analysis_session import _analysis_session
        if getattr(_analysis_session, "active", False):
            return {
                "intent": getattr(_analysis_session, "intent", "unknown"),
                "findings_count": len(getattr(_analysis_session, "findings", []) or []),
                "tools_used": len(getattr(_analysis_session, "tools_used", []) or []),
            }
    except Exception:  # noqa: BLE001
        logger.debug("scout.memory: keine aktive Analysis-Session")
    return None


def _bughunt_summary(obj: Any) -> Optional[dict]:
    """Bughunt-Session-Objekt → kompakte Zusammenfassung."""
    if obj is None:
        return None
    try:
        data = obj.to_dict() if hasattr(obj, "to_dict") else {}
    except Exception:  # noqa: BLE001
        data = {}
    findings = data.get("findings") or []
    order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4}
    severities = [str(f.get("severity")) for f in findings
                  if isinstance(f, dict) and f.get("severity")]
    return {
        "session_id": str(data.get("session_id") or ""),
        "findings_count": len(findings),
        "severity": min(severities, key=lambda s: order.get(s, 9)) if severities else "unknown",
    }


def _get_bughunt_session() -> Optional[dict]:
    """Aktive Bughunt-Session (``bughunt_core`` hat keinen ``get_active_session``)."""
    return _bughunt_summary(_get_bughunt_session_obj())


def _get_bughunt_session_obj() -> Any:
    try:
        from scout.bughunt.bughunt_core import get_tracker, load_session
        tracker = get_tracker()
        if tracker.is_active():
            return load_session(tracker.active_session_id)
    except Exception:  # noqa: BLE001
        logger.debug("scout.memory: kein Bughunt-Session-Objekt")
    return None


def _get_research_session() -> Optional[dict]:
    try:
        from scout.research.research_core import get_active_research
        research = get_active_research()
        if research:
            return {
                "research_id": research.get("id", research.get("research_id", "")),
                "query": research.get("query", ""),
                "sources_count": len(research.get("sources", [])),
            }
    except Exception:  # noqa: BLE001
        logger.debug("scout.memory: keine aktive Research-Session")
    return None


def persist_analysis(store: Any = None) -> bool:
    session = _get_analysis_session()
    if not session:
        return False
    return persist("analysis", {"type": "analysis", **session}, store=store)


def persist_bughunt(store: Any = None) -> bool:
    """Bughunt-Session persistieren; die Session wird nur einmal geladen."""
    session_obj = _get_bughunt_session_obj()
    written = False
    summary = _bughunt_summary(session_obj)
    if summary:
        written = persist("bughunt", {"type": "bughunt", **summary}, store=store)

    # Muster-Ableitung lief bisher im Hook mit — hier bleibt sie, nach dem
    # Schreiben und in try/except (sie darf die Persistenz nicht kippen).
    if session_obj:
        try:
            from scout.bughunt.bughunt_hooks import _auto_deduce_patterns
            _auto_deduce_patterns(session_obj)
        except Exception as exc:  # noqa: BLE001
            logger.debug("scout.memory: Muster-Ableitung fehlgeschlagen: %s", exc)
    return written


def persist_research(store: Any = None) -> bool:
    session = _get_research_session()
    if not session:
        return False
    return persist("research", {"type": "deep_research", **session}, store=store)


def on_post_tool_call(**kwargs: Any) -> None:
    """Leichtgewichtiges Tracking (unveraendert aus dem Vorgaengermodul)."""
    tool_name = kwargs.get("tool_name", "")
    if not tool_name:
        return
    prefixes = {
        "analysis_": "analysis",
        "bug_hunt_": "bughunt",
        "research_": "research",
        "code_": "analysis",
        "firecrawl_": "research",
    }
    for prefix, domain in prefixes.items():
        if tool_name.startswith(prefix):
            logger.debug("scout: %s → %s", tool_name, domain)
            return


def _reset_analysis_session() -> None:
    """Analyse-Session nach dem Persistieren schliessen.

    Ohne Reset bleibt sie ``active`` und wuerde beim naechsten Session-Ende
    erneut geschrieben (Duplikat mit neuem Origin).
    """
    try:
        from scout.analysis.analysis_session import _analysis_session
        _analysis_session.reset()
    except Exception as exc:  # noqa: BLE001
        logger.debug("scout.memory: Analysis-Reset fehlgeschlagen: %s", exc)


def on_session_end(**kwargs: Any) -> None:
    """Beim Session-Ende alle aktiven Sessions persistieren."""
    if backend() == "off":
        logger.debug("scout.memory: Backend off — nichts zu persistieren")
        return
    store = _open_store()
    if store is None:
        return  # _open_store hat bereits gewarnt
    try:
        persist_analysis(store=store)
        persist_bughunt(store=store)
        persist_research(store=store)
    finally:
        _close_store(store)
        _reset_analysis_session()
    logger.debug("scout.memory: on_session_end abgeschlossen")
