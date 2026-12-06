"""
tools/crud.py — CRUD-Operationen: research_start, research_save, research_delete, research_cleanup.
"""

import ipaddress
import json
import logging
import math
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta

from scout.research.research_hooks import reset_tracker

from .base import (
    PLANS_DIR,
    RESULTS_DIR,
    _as_item_list,
    _err,
    _normalize_tags,
    _now,
    _now_dt,
    _ok,
    _read_json,
    _try_create_plan_follow_plan,
    _validate_research_id,
    _write_json,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# research_start
# ---------------------------------------------------------------------------

def _schedules_file():
    """Pfad zur Schedule-Datei — zur Laufzeit aus shared.paths.

    Eine Modul-Konstante wuerde je nach Import-Reihenfolge auf ein anderes
    Verzeichnis zeigen als die Instanz, die schreibt.
    """
    from scout.shared import paths

    return paths.RESULTS_DIR.parent / "schedules.json"


def _register_schedule(research_id: str, query: str, interval: str) -> None:
    """Merkt sich einen wiederkehrenden Recherche-Auftrag.

    Kein Cron im Plugin: ``research_status`` meldet faellige Auftraege, das
    Ausfuehren bleibt beim Aufrufer (Cronjob, Dashboard, Mensch).
    """
    data = _read_json(_schedules_file()) or {}
    if not isinstance(data, dict):
        data = {}
    data[research_id] = {
        "query": query,
        "interval": interval,
        "created_at": _now(),
        "last_run": None,
    }
    _write_json(_schedules_file(), data)


def _unregister_schedule(research_id: str) -> bool:
    """Schedule-Eintrag entfernen (R9-26). True, wenn einer da war."""
    path = _schedules_file()
    data = _read_json(path) or {}
    if not isinstance(data, dict) or research_id not in data:
        return False
    data.pop(research_id, None)
    _write_json(path, data)
    return True


def due_schedules(now: float | None = None) -> list[dict]:
    """Listet faellige Auftraege (Intervall in h/d abgelaufen oder noch nie lief)."""
    import time

    now = time.time() if now is None else now
    data = _read_json(_schedules_file()) or {}
    if not isinstance(data, dict):
        return []

    unit_seconds = {"h": 3600, "d": 86400, "w": 604800}
    due: list[dict] = []
    for research_id, entry in data.items():
        if not isinstance(entry, dict):
            continue
        interval = str(entry.get("interval", "")).strip().lower()
        unit = interval[-1:] if interval else ""
        try:
            amount = float(interval[:-1])
        except (ValueError, IndexError):
            continue
        seconds = amount * unit_seconds.get(unit, 0)
        if seconds <= 0:
            continue
        last = entry.get("last_run")
        last_ts = 0.0
        if last:
            try:
                from datetime import datetime

                last_ts = datetime.fromisoformat(last).timestamp()
            except ValueError:
                last_ts = 0.0
        if now - last_ts >= seconds:
            due.append({"research_id": research_id, "query": entry.get("query", ""),
                        "interval": interval})
    return due


def _run_auto(
    query: str,
    research_id: str,
    depth: int,
    max_sources: int,
    plan: dict,
    plan_note: str,
) -> str:
    """Fuehrt die Recherche sofort aus und speichert das Ergebnis.

    Liefert Fundstellen mit Quellenbezug — die Synthese bleibt beim Modell.
    Ein Fehler des Suchdienstes wird als Fehler gemeldet, nicht als leeres
    Ergebnis verkauft.
    """
    from scout.research.orchestrator import run_research

    try:
        outcome = run_research(query, depth=depth, max_sources=max_sources)
    except Exception as exc:  # noqa: BLE001 - Plugin darf nicht abstuerzen
        logger.warning("auto-research fehlgeschlagen: %s", exc)
        return _err(f"Recherche abgebrochen: {type(exc).__name__}: {exc} (Plan: {research_id})")

    plan["mode"] = "auto"
    plan["sub_queries"] = outcome.plan.sub_queries
    plan["rounds_run"] = outcome.rounds_run
    plan["gaps"] = outcome.gaps
    _write_json(PLANS_DIR / f"{research_id}.json", plan)

    if not outcome.findings:
        return _err(
            f"Recherche ohne Fundstelle: {outcome.error or 'unbekannt'}. "
            f"Plan liegt unter {research_id}; Quellen pruefen oder depth erhoehen."
        )

    status = "partial" if outcome.gaps else "completed"
    saved_raw = research_save({
        "research_id": research_id,
        "summary": (
            f"Automatische Recherche zu '{query}': {len(outcome.findings)} Fundstellen "
            f"aus {len(outcome.sources)} Quellen. Die Fundstellen sind Material — "
            f"die Synthese erfolgt durch das Modell."
        ),
        "status": status,
        "findings": [f.as_dict() for f in outcome.findings],
        "sources": outcome.sources,
    })

    try:
        saved = json.loads(saved_raw)
    except json.JSONDecodeError:
        return saved_raw

    saved.update({
        "mode": "auto",
        "gaps": outcome.gaps,
        "rounds_run": outcome.rounds_run,
        "pages_read": outcome.pages_read,
        "pages_failed": outcome.pages_failed,
        "instruction": (
            "Synthetisiere jetzt aus 'result.findings' eine Antwort auf die Frage und "
            "nenne zu jeder Aussage die Quelle. Offene 'gaps' entweder nachrecherchieren "
            "(research_start mit engerer Frage) oder als offen ausweisen."
            f"{plan_note}"
        ),
    })
    return json.dumps(saved, ensure_ascii=False, default=str)


def research_start(args: dict, **kwargs) -> str:
    """
    Startet eine neue Recherche.

    Validiert die Query, erzeugt eine research_id und legt eine Plan-Datei an.
    Der Agent führt danach die eigentliche Recherche via Firecrawl durch.
    """
    query = str(args.get("query") or "").strip()
    if not query:
        return _err("query ist erforderlich")

    if len(query) < 3:
        return _err("query ist zu kurz (min 3 Zeichen)")

    if query.lower() in ("test", "abc", "foo", "bar", "asdf", "xyz"):
        return _err("query scheint ein Test zu sein — bitte eine aussagekräftige Recherche-Frage eingeben")

    if len(query) > 2000:
        return _err("query ist zu lang (max 2000 Zeichen)")

    depth = max(1, min(5, int(args.get("depth", 3))))
    max_sources = max(1, min(50, int(args.get("max_sources", 10))))

    research_id = str(uuid.uuid4())[:8]

    plan = {
        "id": research_id,
        "query": query,
        "depth": depth,
        "max_sources": max_sources,
        "status": "planned",
        "created_at": _now(),
    }
    _write_json(PLANS_DIR / f"{research_id}.json", plan)

    # Tracker für post_tool_call Hook initialisieren
    try:
        from scout.research.research_hooks import reset_tracker
        reset_tracker(research_id)
    except ImportError as e:
        logger.debug("reset_tracker import skipped: %s", e)

    # Plan im plan_follow Plugin anlegen (lose Kopplung via Registry)
    plan_follow_result = _try_create_plan_follow_plan(query, research_id)
    plan_note = ""
    if plan_follow_result:
        if plan_follow_result.get("status") == "created":
            plan_note = (
                f"\n📋 Plan im plan_follow Plugin erstellt (ID: {plan_follow_result.get('plan_id', '?')}). "
                f"Nutze plan_current() um den ersten Task zu sehen."
            )
        elif plan_follow_result.get("error"):
            plan_note = f"\n⚠️ plan_follow Plugin verfügbar aber Fehler: {plan_follow_result['error']}"

    mode = str(args.get("mode", "plan") or "plan").strip().lower()
    schedule = str(args.get("schedule", "") or "").strip()

    if schedule:
        _register_schedule(research_id, query, schedule)

    if mode == "auto":
        return _run_auto(query, research_id, depth, max_sources, plan, plan_note)

    return _ok({
        "research_id": research_id,
        "status": "planned",
        "query": query,
        "depth": depth,
        "max_sources": max_sources,
        "plan_follow": plan_follow_result,
        "instruction": (
            f"Recherche gestartet (ID: {research_id}). Führe jetzt die Recherche durch:\n"
            f"1. firecrawl_search(query='{query}', limit={max_sources})\n"
            f"2. firecrawl_scrape für jede relevante Quelle\n"
            f"3. Optional: firecrawl_agent für tiefere Recherche\n"
            f"4. Analysiere die Ergebnisse und erstelle eine Zusammenfassung\n"
            f"5. Rufe research_save(research_id='{research_id}', ...) auf, um zu speichern"
            f"{plan_note}"
        ),
        "plan": plan,
    })


MAX_RESULTS = 100


def _enforce_max_results() -> None:
    """Löscht die ältesten Results wenn MAX_RESULTS überschritten."""
    if not RESULTS_DIR.exists():
        return
    files = sorted(RESULTS_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime)
    while len(files) > MAX_RESULTS:
        oldest = files.pop(0)
        try:
            oldest.unlink()
        except OSError as e:
            logger.debug("cleanup unlink failed: %s", e)


# ---------------------------------------------------------------------------
# research_save
# ---------------------------------------------------------------------------

def _normalize_findings_report(findings) -> tuple[list[dict], list[str]]:
    """Findings normalisieren — und melden, was verworfen wurde (R8-D-05).

    Ein einzelnes Finding-Dict wird als Ein-Element-Liste behandelt, ein
    nicht-leerer String als ein Finding. Nur wirklich Leeres/unbrauchbares
    verschwindet — dann aber mit Warnung, damit die Antwort nicht still
    ``completed`` mit ``findings_count: 0`` meldet.
    """
    warnings: list[str] = []
    if isinstance(findings, str):
        text = findings.strip()
        if not text:
            warning = "findings ignoriert: leerer String"
            logger.warning("research_save: %s", warning)
            return [], [warning]
        try:
            findings = json.loads(text)
        except (json.JSONDecodeError, TypeError, ValueError):
            return [{"finding": text, "sources": []}], []
    if isinstance(findings, dict):
        findings = [findings]
    if not isinstance(findings, list):
        warnings.append(f"findings ignoriert: Typ {type(findings).__name__}")
        logger.warning("research_save: %s", warnings[-1])
        return [], warnings
    normalized: list[dict] = []
    for idx, f in enumerate(findings):
        if isinstance(f, dict):
            text = (f.get("finding") or f.get("title") or f.get("description")
                    or f.get("detail") or f.get("text") or "")
            normalized.append({
                "finding": str(text),
                # R8-D-04: `sources` als String wurde zeichenweise zerlegt
                # ("https://x" -> 17 Ein-Buchstaben-Quellen). Dieselbe
                # Normalisierung wie bei `tags` (R7-26): String/Liste -> Liste
                # von Strings, Komma trennt, Nicht-Strings fallen weg.
                "sources": _normalize_tags(f.get("sources")),
            })
        elif isinstance(f, str):
            if f.strip():
                normalized.append({"finding": f, "sources": []})
            else:
                warnings.append(f"findings[{idx}]: leerer String ignoriert")
        else:
            warnings.append(f"findings[{idx}]: Typ {type(f).__name__} ignoriert")
    for warning in warnings:
        logger.warning("research_save: %s", warning)
    return normalized, warnings


def _normalize_findings(findings) -> list[dict]:
    """Nur die Liste — Rueckwaertskompatibilitaet fuer bestehende Aufrufer."""
    return _normalize_findings_report(findings)[0]


def _as_relevance(value, default: float = 0.5) -> float:
    """Relevance robust lesen (R7-25).

    ``float(s.get("relevance", 0.5))`` warf bei ``relevance: null`` TypeError
    und bei ``"hoch"`` ValueError — der ganze ``research_save`` brach ab, die
    Recherche war verloren. Nicht-Numerisches faellt auf den Default zurueck.

    R8-D-16: ``"nan"``, ``"inf"`` und ``float("nan")`` sind numerisch, aber kein
    gueltiger JSON-Wert — sie wurden als ``NaN``/``Infinity`` in die
    Ergebnisdatei geschrieben und jeder Nicht-Python-Parser brach daran ab.
    ``math.isfinite`` schickt sie auf denselben Default-Pfad.
    """
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        relevance = float(value)
        return relevance if math.isfinite(relevance) else default
    if isinstance(value, str):
        try:
            relevance = float(value.strip())
        except ValueError:
            return default
        return relevance if math.isfinite(relevance) else default
    return default


def research_save(args: dict, **kwargs) -> str:
    """
    Speichert die Ergebnisse einer Recherche.

    findings und sources werden als native Arrays akzeptiert (kein JSON-String mehr).
    """
    # B8/R7-25: ``null`` kommt vom Host durchaus an (kwargs-Pfad, Legacy-
    # Einzeltool); ``.strip()`` auf None warf AttributeError.
    research_id = str(args.get("research_id") or "").strip()
    if not research_id:
        return _err("research_id ist erforderlich")

    err = _validate_research_id(research_id)
    if err:
        return _err(err)

    plan_path = PLANS_DIR / f"{research_id}.json"
    result_path = RESULTS_DIR / f"{research_id}.json"

    if not plan_path.exists() and not result_path.exists():
        return _err(f"Keine Recherche mit ID '{research_id}' gefunden. research_start aufrufen.")

    if result_path.exists():
        return _err(f"Recherche '{research_id}' bereits gespeichert. "
                     "Mit research_delete() löschen vor erneutem Speichern.")

    summary = str(args.get("summary") or "").strip()
    if not summary:
        return _err("summary ist erforderlich")

    status = args.get("status", "completed")
    if status not in ("completed", "partial", "failed"):
        return _err("status muss 'completed', 'partial' oder 'failed' sein")

    # findings als natives Array (Abwärtskompatibel: auch JSON-String)
    # R8-D-05: Dict/String werden nicht mehr still verworfen; was wegfaellt,
    # steht als `warnings`/`dropped` in der Antwort.
    findings, findings_warnings = _normalize_findings_report(args.get("findings", []))

    # sources als natives Array (Abwärtskompatibel: auch JSON-String)
    sources = _as_item_list(args.get("sources", []))
    normalized_src = []
    for s in sources:
        if isinstance(s, dict):
            normalized_src.append({
                "url": str(s.get("url", "")),
                "title": str(s.get("title", "")),
                # R7-25: null/"hoch" warfen TypeError/ValueError und rissen den
                # ganzen Save mit — Default 0.5 statt Absturz.
                "relevance": _as_relevance(s.get("relevance")),
            })
        elif isinstance(s, str):
            normalized_src.append({"url": s, "title": s, "relevance": 0.5})
    sources = normalized_src

    # Plan laden wenn vorhanden
    plan = _read_json(plan_path)

    result = {
        "id": research_id,
        "query": plan.get("query", ""),
        "depth": plan.get("depth", 0),
        "summary": summary,
        "findings": findings,
        "sources": sources,
        # R7-26: ein String wurde woertlich gespeichert — Filter/Stats liefen
        # danach zeichenweise. Immer Liste von Strings.
        "tags": _normalize_tags(args.get("tags")),
        "status": status,
        "created_at": plan.get("created_at", ""),
        "saved_at": _now(),
    }
    # R8-D-16: ``_write_json`` schreibt kein ungueltiges JSON mehr; wenn das
    # Schreiben trotzdem scheitert, muss es als Fehlerantwort ankommen statt als
    # Traceback (der Plan bleibt dann liegen, damit ein Retry moeglich ist).
    try:
        _write_json(result_path, result)
    except (OSError, ValueError) as exc:
        logger.error("research_save: Ergebnis nicht schreibbar: %s", exc)
        return _err(f"Ergebnis konnte nicht gespeichert werden: {exc}")

    # Cleanup plan file
    if plan_path.exists():
        plan_path.unlink()

    # Tracker zurücksetzen — nach research_save kein stale track mehr
    reset_tracker(None)

    # Max-Limit: älteste Results löschen wenn > 100
    _enforce_max_results()

    # Zusammenfassung fuer die Persistenz (Session-Ende / fts5_memory_add)
    memory_summary = summary[:2000]

    return _ok({
        "research_id": research_id,
        "status": status,
        "query": result["query"],
        "depth": result["depth"],
        "findings_count": len(findings),
        "sources_count": len(sources),
        # R8-D-05: nichts verschwindet still — Anzahl + Begruendung.
        "dropped": len(findings_warnings),
        "warnings": findings_warnings,
        "instruction": (
            f"Ergebnisse gespeichert (ID: {research_id}). Die Zusammenfassung wird beim "
            f"Session-Ende automatisch ins lokale fts5-memory geschrieben (scope='research').\n"
            f"Wiederfinden: research_search(query='...') oder "
            f"fts5_memory_search(query='...', scope='research').\n"
            f"Zusammenfassung ({len(memory_summary)} Zeichen): {memory_summary[:200]}"
        ),
        "result": result,
    })


# ---------------------------------------------------------------------------
# research_delete
# ---------------------------------------------------------------------------

def research_delete(args: dict, **kwargs) -> str:
    """Löscht eine Recherche inklusive Plan- und Ergebnis-Dateien."""
    research_id = str(args.get("research_id") or "").strip()
    if not research_id:
        return _err("research_id ist erforderlich")

    err = _validate_research_id(research_id)
    if err:
        return _err(err)

    plan_path = PLANS_DIR / f"{research_id}.json"
    result_path = RESULTS_DIR / f"{research_id}.json"

    deleted_plan = False
    deleted_result = False

    if plan_path.exists():
        plan_path.unlink()
        deleted_plan = True

    if result_path.exists():
        result_path.unlink()
        deleted_result = True

    if not deleted_plan and not deleted_result:
        return _err(f"Keine Recherche mit ID '{research_id}' gefunden.")

    # R9-26: der Schedule-Eintrag blieb stehen und meldete danach faellige
    # Auftraege fuer eine geloeschte Recherche.
    deleted_schedule = _unregister_schedule(research_id)

    return _ok({
        "research_id": research_id,
        "deleted_plan": deleted_plan,
        "deleted_result": deleted_result,
        "deleted_schedule": deleted_schedule,
        "message": f"Recherche {research_id} gelöscht.",
    })


# ---------------------------------------------------------------------------
# research_cleanup
# ---------------------------------------------------------------------------

def research_cleanup(args: dict, **kwargs) -> str:
    """Bereinigt alte oder verwaiste Research-Daten."""
    action = args.get("action", "plans")
    older_than_days = max(1, int(args.get("older_than_days", 30)))
    cutoff = _now_dt() - timedelta(days=older_than_days)

    if action not in ("plans", "all"):
        return _err("action muss 'plans' oder 'all' sein")

    deleted_plans = 0
    deleted_results = 0

    if action in ("plans", "all"):
        for f in list(PLANS_DIR.glob("*.json")):
            data = _read_json(f)
            created = data.get("created_at", "")
            if created:
                try:
                    created_dt = datetime.fromisoformat(created)
                    if created_dt < cutoff:
                        rid = data.get("id", f.stem)
                        if not (RESULTS_DIR / f"{rid}.json").exists():
                            f.unlink()
                            deleted_plans += 1
                except (ValueError, TypeError):
                    logger.warning("Überspringe Plan %s: ungültiges created_at '%s'", f.name, created)

    if action == "all":
        for f in list(RESULTS_DIR.glob("*.json")):
            data = _read_json(f)
            saved = data.get("saved_at", "")
            if saved:
                try:
                    saved_dt = datetime.fromisoformat(saved)
                    if saved_dt < cutoff:
                        f.unlink()
                        deleted_results += 1
                except (ValueError, TypeError):
                    logger.warning("Überspringe Ergebnis %s: ungültiges saved_at '%s'", f.name, saved)

    return _ok({
        "action": action,
        "older_than_days": older_than_days,
        "deleted_plans": deleted_plans,
        "deleted_results": deleted_results,
        "message": (
            f"Cleanup abgeschlossen: {deleted_plans} Orphan-Plans und "
            f"{deleted_results} alte Ergebnisse gelöscht (älter als {older_than_days} Tage)."
        ),
    })


# ---------------------------------------------------------------------------
# research_tag
# ---------------------------------------------------------------------------

def research_tag(args: dict, **kwargs) -> str:
    """Verwaltet Tags für eine Recherche (add/remove/set/clear)."""
    research_id = str(args.get("research_id") or "").strip()
    if not research_id:
        return _err("research_id ist erforderlich")

    err = _validate_research_id(research_id)
    if err:
        return _err(err)

    tags = [t.lower().replace(" ", "-") for t in _normalize_tags(args.get("tags"))]
    action = args.get("action", "add")

    # Lade existierendes Result
    result_path = RESULTS_DIR / f"{research_id}.json"
    plan_path = PLANS_DIR / f"{research_id}.json"

    data = _read_json(result_path)
    if not data:
        data = _read_json(plan_path)
    if not data:
        return _err(f"Keine Recherche mit ID '{research_id}' gefunden.")

    existing = data.get("tags", [])
    if not isinstance(existing, list):
        existing = []

    if action == "add":
        combined = list(dict.fromkeys(existing + tags))  # dedupliziert, Reihenfolge erhalten
    elif action == "remove":
        combined = [t for t in existing if t not in set(tags)]
    elif action == "set":
        combined = tags
    elif action == "clear":
        combined = []
    else:
        return _err(f"Unbekannte Aktion '{action}'. Erlaubt: add, remove, set, clear")

    data["tags"] = combined
    path = result_path if result_path.exists() else plan_path
    _write_json(path, data)

    return _ok({
        "research_id": research_id,
        "tags": combined,
        "action": action,
        "tag_count": len(combined),
    })


# ---------------------------------------------------------------------------
# research_update
# ---------------------------------------------------------------------------

def _update_summary(data: dict, args: dict) -> bool:
    """Extrahiert und setzt summary aus args."""
    if "summary" in args and isinstance(args.get("summary"), str):
        data["summary"] = args["summary"].strip()
        return True
    return False


def _update_status(data: dict, args: dict) -> str | None:
    """Extrahiert und validiert status aus args. Gibt Fehler-String oder None zurück."""
    if "status" not in args:
        return None
    status = args["status"]
    valid = {"completed", "partial", "failed"}
    if status not in valid:
        return "status muss 'completed', 'partial' oder 'failed' sein"
    data["status"] = status
    return None  # success


def _parse_items(raw) -> list:
    """Parst append_findings/append_sources aus str oder list."""
    items = raw
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except (json.JSONDecodeError, TypeError):
            items = []
    return items if isinstance(items, list) else []


def _append_findings(data: dict, args: dict) -> bool:
    """Hängt Findings an bestehende Recherche an."""
    raw = args.get("append_findings")
    if raw is None:
        return False
    items = _parse_items(raw)
    for f in items:
        if isinstance(f, dict):
            text = (f.get("finding") or f.get("title") or f.get("description") or "")
            data.setdefault("findings", []).append({
                "finding": str(text),
                # R9-10: denselben Normalisierer wie der Save-Pfad benutzen.
                # Vorher lief ``f.get("sources")`` roh durch, ein String wurde
                # zeichenweise als 17 Ein-Buchstaben-Quellen persistiert.
                "sources": _normalize_tags(f.get("sources")),
            })
        elif isinstance(f, str):
            data.setdefault("findings", []).append({"finding": f, "sources": []})
    return True


def _append_sources(data: dict, args: dict) -> bool:
    """Hängt Quellen an bestehende Recherche an."""
    raw = args.get("append_sources")
    if raw is None:
        return False
    items = _parse_items(raw)
    for s in items:
        if isinstance(s, dict):
            data.setdefault("sources", []).append({
                "url": str(s.get("url", "")),
                "title": str(s.get("title", "")),
                # R9-10: ``float("hoch")`` warf ValueError und brach das
                # gesamte Update ab (R7-25 nur im Save-Pfad gefixt).
                "relevance": _as_relevance(s.get("relevance")),
            })
        elif isinstance(s, str):
            data.setdefault("sources", []).append({"url": s, "title": s, "relevance": 0.5})
    return True


def _dispatch_update_action(action: str, args: dict) -> str:
    """Leitet die in research_update gebuendelten Aktionen weiter.

    Die frueheren Einzel-Tools (research_delete/tag/verify/merge/compare) sind
    in 0.6.0 nicht mehr registriert; ihre Implementierungen bleiben und werden
    hier aufgerufen. Import lokal, weil export.py seinerseits crud nutzt.
    """
    if action == "delete":
        return research_delete(args)
    if action == "tag":
        # research_tag erwartet action=add|remove|set|clear — hier heisst das
        # Feld tag_action, weil ``action`` schon fuer den Dispatch belegt ist.
        tag_args = dict(args)
        tag_args["action"] = str(args.get("tag_action", "add") or "add")
        return research_tag(tag_args)
    if action == "verify":
        return research_verify(args)
    if action in ("merge", "compare"):
        from scout.research.tools.export import research_compare, research_merge

        return research_merge(args) if action == "merge" else research_compare(args)
    return _err(
        f"Unbekannte action '{action}'. Erlaubt: patch, delete, tag, verify, merge, compare"
    )


def research_update(args: dict, **kwargs) -> str:
    """Aktualisiert eine bestehende Recherche oder fuehrt eine gebuendelte Aktion aus."""
    action = str(args.get("action", "patch") or "patch").strip().lower()
    if action != "patch":
        return _dispatch_update_action(action, args)

    # ``append``-Objekt entpacken (Schema-Form); flache Felder bleiben gueltig.
    nested_append = args.get("append")
    if isinstance(nested_append, dict):
        args = dict(args)
        if "findings" in nested_append and "append_findings" not in args:
            args["append_findings"] = nested_append["findings"]
        if "sources" in nested_append and "append_sources" not in args:
            args["append_sources"] = nested_append["sources"]

    research_id = str(args.get("research_id") or "").strip()
    if not research_id:
        return _err("research_id ist erforderlich")

    err = _validate_research_id(research_id)
    if err:
        return _err(err)

    result_path = RESULTS_DIR / f"{research_id}.json"
    _ = PLANS_DIR / f"{research_id}.json"  # ensure dir referenced

    if not result_path.exists():
        return _err(f"Keine gespeicherte Recherche mit ID '{research_id}' gefunden. "
                     "research_save zuerst aufrufen oder research_start für neue Recherche.")

    data = _read_json(result_path)
    if not data:
        return _err(f"Recherche '{research_id}' ist korrupt. Mit research_delete löschen.")

    updated = _update_summary(data, args)

    status_err = _update_status(data, args)
    if status_err:
        return _err(status_err)
    if "status" in args:
        updated = True

    if _append_findings(data, args):
        updated = True

    if _append_sources(data, args):
        updated = True

    if not updated:
        return _err("Keine Änderungen vorgenommen. Unterstützte Felder: summary, status, append_findings, append_sources")

    data["updated_at"] = _now()
    _write_json(result_path, data)

    return _ok({
        "research_id": research_id,
        "updated": True,
        "findings_count": len(data.get("findings", [])),
        "sources_count": len(data.get("sources", [])),
        "updated_at": data["updated_at"],
    })


# ---------------------------------------------------------------------------
# research_verify — Citation-Accuracy-Prüfung
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# URL-Sicherheit fuer research_verify (Review #157391 Punkt 3)
# ---------------------------------------------------------------------------
# Vorher wurde jede gespeicherte URL ungeprueft mit HEAD angefragt: file://,
# LAN-Adressen und Cloud-Metadata-Endpunkte inklusive. Jetzt gilt dieselbe
# Policy wie bei Hermes' eigenen URL-Tools (tools.url_safety.is_safe_url) und
# Redirects werden nicht verfolgt, weil das Ziel sonst ungeprueft waere.

_PRIVATE_HOSTNAMES = re.compile(
    r"^(localhost|.*\.localhost|.*\.local|.*\.internal|metadata\.google\.internal"
    r"|metadata\.goog|instance-data.*)$",
    re.IGNORECASE,
)


def _ip_is_public(ip: ipaddress._BaseAddress) -> bool:
    return not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
        or ip.is_multicast or ip.is_unspecified
    )


def _fallback_is_safe_url(url: str) -> bool:
    """Ersatz fuer tools.url_safety.is_safe_url, wenn das Host-Modul fehlt."""
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme.lower() not in ("http", "https"):
            return False
        host = (parts.hostname or "").strip().lower()
        if not host or _PRIVATE_HOSTNAMES.match(host):
            return False
        try:
            return _ip_is_public(ipaddress.ip_address(host))
        except ValueError:
            # R12 (C009): bewusst — kein IP-Literal, also kein Grund es als oeffentlich zu werten.
            pass
        try:
            infos = socket.getaddrinfo(host, parts.port or 80, proto=socket.IPPROTO_TCP)
        except OSError:
            return False
        return all(_ip_is_public(ipaddress.ip_address(info[4][0])) for info in infos)
    except Exception:  # noqa: BLE001 - im Zweifel ablehnen
        return False


def _safe_url_checker():
    """Hermes-Policy, falls importierbar — sonst der lokale Ersatz."""
    try:
        from tools.url_safety import is_safe_url  # oeffentliche Host-API
    except Exception:  # noqa: BLE001 - Standalone-Betrieb
        return _fallback_is_safe_url
    return is_safe_url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """3xx nicht verfolgen: das Ziel waere ungeprueft (SSRF ueber Redirect)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


_VERIFY_OPENER = urllib.request.build_opener(_NoRedirect)


def _url_allowed(url: str) -> tuple[bool, str]:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() not in ("http", "https"):
        return False, f"Schema '{parts.scheme or '?'}' nicht erlaubt (nur http/https)"
    if not _safe_url_checker()(url):
        return False, "Ziel ist nicht oeffentlich erreichbar (privat/intern/metadata)"
    return True, ""


def research_verify(args: dict, **kwargs) -> str:
    """
    Prüft Quellen-URLs auf Erreichbarkeit und validiert Findings.

    Führt HTTP HEAD/GET-Checks für alle Quellen-URLs durch
    und meldet tote oder nicht erreichbare Quellen.
    """
    research_id = str(args.get("research_id") or "").strip()
    if not research_id:
        return _err("research_id ist erforderlich")

    err = _validate_research_id(research_id)
    if err:
        return _err(err)

    result_path = RESULTS_DIR / f"{research_id}.json"
    if not result_path.exists():
        return _err(f"Keine gespeicherte Recherche mit ID '{research_id}' gefunden.")

    data = _read_json(result_path)
    if not data:
        return _err("Recherche-Daten sind korrupt.")

    sources = data.get("sources", [])
    if not sources:
        return _ok({
            "research_id": research_id,
            "total_sources": 0,
            "verified": 0,
            "failed": 0,
            "details": [],
            "message": "Keine Quellen zu prüfen.",
        })

    results = []
    verified = 0
    failed = 0

    for s in sources:
        url = s.get("url", "") if isinstance(s, dict) else str(s)
        if not url:
            continue

        allowed, reason = _url_allowed(url)
        if not allowed:
            failed += 1
            results.append({"url": url, "status": "refused", "error": reason})
            continue

        try:
            req = urllib.request.Request(url, method="HEAD")
            req.add_header("User-Agent", "Mozilla/5.0 (compatible; DeepResearch/1.0)")
            # Kein Redirect-Following: das Ziel waere ungeprueft (SSRF).
            resp = _VERIFY_OPENER.open(req, timeout=10)
            status = "ok" if resp.status < 400 else "error"
            if status == "ok":
                verified += 1
            else:
                failed += 1
            results.append({
                "url": url,
                "status": status,
                "http_code": resp.status,
            })
        except (urllib.error.URLError, urllib.error.HTTPError) as e:
            code = getattr(e, "code", 0)
            failed += 1
            redirect = code in (301, 302, 303, 307, 308)
            results.append({
                "url": url,
                "status": "redirect" if redirect else "error",
                "note": "Redirect nicht verfolgt (Ziel ungeprueft)" if redirect else "",
                "http_code": code,
                "error": str(e.reason) if hasattr(e, "reason") else str(e),
            })
        except Exception as e:
            failed += 1
            results.append({
                "url": url,
                "status": "error",
                "http_code": 0,
                "error": str(e),
            })

    return _ok({
        "research_id": research_id,
        "total_sources": len(sources),
        "verified": verified,
        "failed": failed,
        "details": results[:20],
        "message": (
            f"{verified}/{len(sources)} Quellen erreichbar. "
            f"{failed} Quellen nicht erreichbar."
        ),
    })


# ---------------------------------------------------------------------------
# research_auto — Autonome Recherche via Sub-Agent
# ---------------------------------------------------------------------------

def research_auto(args: dict, **kwargs) -> str:
    """
    Startet eine vollautonome Recherche.

    Rüstet einen Sub-Agenten aus (via delegate_task/deep-research skill)
    der selbstständig: firecrawl_search → firecrawl_scrape → synthesize → save
    durchführt.
    """
    query = str(args.get("query") or "").strip()
    if not query:
        return _err("query ist erforderlich")

    depth = max(1, min(5, int(args.get("depth", 3))))
    max_sources = max(1, min(20, int(args.get("max_sources", 5))))

    # Intern research_start aufrufen, um Plan + Tracking zu initialisieren
    start_result = research_start({"query": query, "depth": depth, "max_sources": max_sources})
    import json as _json
    start_data = _json.loads(start_result)
    if "error" in start_data:
        return start_result
    research_id = start_data["research_id"]

    # Für den Agenten: Erstelle eine Step-by-Step Instruction
    instruction = (
        f"Führe eine autonome Recherche zum Thema '{query}' durch (ID: {research_id}, Tiefe: {depth}):\n\n"
        f"1. **Quellen suchen:** firecrawl_search(query='{query}', limit={max_sources})\n"
        f"   - Öffne jede gefundene Quelle\n"
        f"2. **Inhalte extrahieren:** firecrawl_scrape(url, formats=['markdown'], onlyMainContent=True)\n"
        f"   - Extrahiere die Hauptinhalte aus jeder Quelle\n"
        f"3. **Analysieren:** Arbeite die Ergebnisse durch und identifiziere Key Findings\n"
        f"4. **Speichern:** Rufe research_save(\n"
        f'     research_id="{research_id}",\n'
        f'     summary="<Deine Zusammenfassung>",\n'
        f'     findings=[{{"finding": "<Finding 1>", "sources": ["<url>"]}}, ...],\n'
        f'     sources=[{{"url": "<url>", "title": "<Titel>", "relevance": 0.9}}, ...],\n'
        f'     status="completed"\n'
        f"   ) auf\n"
        f"5. **Wiederfinden:** fts5_memory_search(query='...', scope='research') "
        f"(Persistenz laeuft automatisch beim Session-Ende)\n\n"
        f"Wenn die Recherche abgeschlossen ist, präsentiere dem User die Ergebnisse."
    )

    return _ok({
        "research_id": research_id,
        "query": query,
        "depth": depth,
        "max_sources": max_sources,
        "auto_mode": True,
        "instruction": instruction,
        "message": f"Autonome Recherche gestartet (ID: {research_id}). Folge der Anleitung um die Recherche durchzuführen.",
    })
