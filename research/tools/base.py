"""
tools/base.py — Gemeinsame Helfer für das Deep Research Plugin.

Stellt _ok/_err Formatierung, JSON-IO, Pfad-Validierung und
Plan-Follow-Integration als lose gekoppelte Module bereit.
"""

import json
import logging
import math
import os
import stat
import time
import typing
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scout._fmt import fmt_err, fmt_ok
from scout.shared import paths as _paths

logger = logging.getLogger(__name__)

PLUGIN_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = _paths.RESEARCH_DIR
PLANS_DIR = _paths.PLANS_DIR
RESULTS_DIR = _paths.RESULTS_DIR

# Ensure directories exist on first import
_paths.ensure_dirs()


# ---------------------------------------------------------------------------
# Zeit
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _now_dt() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# JSON-IO
# ---------------------------------------------------------------------------

def _read_json(path: Path) -> dict:
    """JSON lesen und Liste-Felder normalisieren.

    R7-27: ``findings``/``sources``/``tags`` koennen als ``null`` oder String
    in der Datei stehen. Jeder Leser (search, status, stats, export, Hooks)
    bekommt hier schon eine Liste — sonst stirbt er beim Iterieren.
    """
    if path.exists():
        try:
            return _normalize_result(json.loads(path.read_text()))
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            return {}
    return {}


#: R8-D-15: Tempdateien, die aelter sind, gelten als Leiche eines gekillten
#: Writers. Bewusst grosszuegig — die Tempdatei eines parallel laufenden
#: Writers darf nie weggeraeumt werden.
STALE_TMP_MAX_AGE_SECONDS = 3600


def _resolve_write_target(path: Path) -> Path:
    """Zielpfad fuer ``os.replace`` — R8-D-14: Symlink-Ziel statt Link.

    ``os.replace(tmp, path)`` tauscht den *Verzeichniseintrag* ``path``. Ist das
    ein Symlink (``results/x.json -> /data/x.json``), zeigt der Link danach auf
    einen neuen Inode im results-Verzeichnis, waehrend das eigentliche Ziel
    seinen alten Inhalt behaelt — zwei Staende, die auseinanderlaufen, und ein
    Leser ueber den Link sieht nicht, was ein Leser des Ziels sieht.

    **Entscheidung (D-14): Follow.** Es wird in das aufgeloeste Ziel
    geschrieben. Begruendung: ein Symlink an dieser Stelle ist eine bewusste
    Administrations-Entscheidung (Datenverzeichnis auf ein anderes Volume),
    kein Angriffsvektor — wer den Datenordner beschreiben kann, kann dort
    ohnehin jede Datei anlegen oder ersetzen. Die Alternative ("bewusst
    ersetzen") wuerde genau den vom Befund beschriebenen Datenverlust
    erzeugen. Nicht gefolgt wird nur, wenn die Aufloesung fehlschlaegt
    (Symlink-Schleife) oder auf ein Verzeichnis zeigt; dann bleibt es beim
    bisherigen Replace-Verhalten, mit Warnung.
    """
    if not path.is_symlink():
        return path
    try:
        target = path.resolve(strict=False)
    except (OSError, RuntimeError) as exc:  # Symlink-Schleife
        logger.warning("_write_json: Symlink %s nicht aufloesbar (%s)", path, exc)
        return path
    if target == path or target.is_dir():
        logger.warning("_write_json: Symlink %s zeigt nicht auf eine Datei — ersetze den Link", path)
        return path
    logger.debug("_write_json: schreibe in Symlink-Ziel %s (statt %s)", target, path)
    return target


def _cleanup_stale_tmp_files(target: Path, max_age: float = STALE_TMP_MAX_AGE_SECONDS) -> None:
    """R8-D-15: verwaiste Tempdateien *derselben* Zieldatei aufraeumen.

    Ein SIGKILL mitten im Write laesst ``.<name>.<pid>.<hex>.tmp`` liegen, weil
    das ``finally`` dann nie laeuft; bisher raeumte das niemand auf. Der
    naechste Write auf dieselbe Datei uebernimmt das.

    Grenzen des Aufraeumens: nur das eigene Namensmuster
    (``.<ziel>.*.tmp`` — nie fremde Dateien) und nur Dateien, die aelter als
    ``max_age`` sind, damit die Tempdatei eines gerade laufenden parallelen
    Writers unberuehrt bleibt. Leser brauchen den Sweep nicht: ``*.json``-Globs
    sehen ``.<name>.*.tmp`` nicht.
    """
    try:
        candidates = list(target.parent.glob(f".{target.name}.*.tmp"))
    except OSError:  # pragma: no cover - unlesbares Verzeichnis
        return
    cutoff = time.time() - max_age
    for candidate in candidates:
        try:
            if candidate.stat().st_mtime >= cutoff:
                continue
            candidate.unlink()
            logger.debug("_write_json: verwaiste Tempdatei entfernt: %s", candidate)
        except OSError:  # pragma: no cover - Wettlauf mit anderem Aufraeumer
            continue


def _preserve_mode(tmp: Path, target: Path) -> None:
    """R8-D-13: Rechte der Zieldatei uebernehmen, sonst 0600.

    ``os.replace`` tauscht den Inode: die neue Datei haette ``0666 & ~umask``
    (typisch ``0664``) und eine per ``chmod 600`` geschuetzte Ergebnisdatei
    waere nach dem naechsten Write gruppenlesbar. Vorhandene Rechte werden
    deshalb explizit auf die Tempdatei gesetzt; neue Dateien bekommen 0600.
    Das ``chmod`` passiert vor dem Rename, also ist die *sichtbare* Datei nie
    breiter als vorher (die Tempdatei selbst existiert nur Millisekunden unter
    einem nicht vorhersagbaren Namen und wird im ``finally`` entfernt).
    """
    try:
        mode = stat.S_IMODE(target.stat().st_mode)
    except OSError:
        mode = 0o600
    os.chmod(tmp, mode)


def _json_safe(value: Any) -> Any:
    """R8-D-16: ``NaN``/``Infinity`` sind kein gueltiges JSON (RFC 8259).

    ``json.dumps`` schreibt sie per Default als ``NaN``/``Infinity``; Python
    liest das wieder, jeder andere Parser (Node, jq, Browser) bricht ab. Statt
    die Datei kaputtzuschreiben, wird der Wert ``None`` (JSON ``null``).
    """
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def _write_json(path: Path, data: dict) -> None:
    """JSON atomar schreiben (R5-21), ohne Rechte zu verbreitern (R8-D-13).

    ``path.write_text`` truncatet die Zieldatei und schreibt dann. Ein
    paralleler Leser (search, status, Hooks) sah in diesem Fenster eine leere
    oder halbe Datei — gemessen 344-mal. Deshalb: erst in eine Tempdatei im
    selben Verzeichnis schreiben, dann per ``os.replace`` umbenennen; der
    Leser sieht entweder den alten oder den neuen vollstaendigen Stand.

    Der Helper ist die einzige Schreibstelle fuer Plan-/Ergebnis-/Tracker-
    Dateien. ``research_hooks`` benutzt ihn ebenfalls (R7-22): dort stand noch
    ``TRACKER_PATH.write_text`` und lieferte 6967 leere/kaputte Reads bei 4000
    Writes.

    Runde 8 haengt vier Eigenschaften an denselben Weg:

    * D-14: ein Symlink wird nicht ersetzt, sondern sein Ziel beschrieben.
    * D-15: verwaiste ``.<name>.*.tmp`` derselben Datei werden aufgeraeumt.
    * D-13: die Rechte der Zieldatei bleiben erhalten (neue Dateien: 0600).
    * D-16: ``NaN``/``Infinity`` erreichen die Datei nicht (``allow_nan=False``
      als letzte Sperre, nachdem ``_json_safe`` sie ersetzt hat).
    """
    target = _resolve_write_target(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    _cleanup_stale_tmp_files(target)
    try:
        payload = json.dumps(
            _json_safe(data), indent=2, ensure_ascii=False, allow_nan=False
        )
    except (TypeError, ValueError) as exc:
        # D-16: lieber ein klarer Fehler als eine Datei, die kein Parser liest.
        raise ValueError(
            f"_write_json({target.name}): Daten nicht als JSON schreibbar: {exc}"
        ) from exc
    tmp = target.with_name(f".{target.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_text(payload, encoding="utf-8")
        _preserve_mode(tmp, target)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def _as_item_list(value: Any) -> list:
    """``null``/Skalar/JSON-String als Liste (R7-27).

    Ergebnisse wurden ungeprueft gespeichert: ``findings: null`` oder
    ``sources: null`` liessen jeden Leser (search, status, stats, Hook) beim
    Iterieren mit ``TypeError`` sterben; ein JSON-String wurde zeichenweise
    durchlaufen.
    """
    if isinstance(value, list):
        return value
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text[:1] in ("[", "{"):
            try:
                parsed = json.loads(text)
            except (json.JSONDecodeError, ValueError):
                return [text]
            if isinstance(parsed, list):
                return parsed
        return [text]
    return [value]


def _normalize_tags(value: Any) -> list[str]:
    """Tags immer als Liste von Strings (R7-26).

    ``research_save(tags="docker, k8s")`` speicherte den String woertlich ab;
    Filter und Stats iterierten danach ueber Zeichen. Kommas trennen, Nicht-
    Strings werden verworfen, Reihenfolge bleibt, Duplikate fallen weg.
    """
    if isinstance(value, str):
        raw: list = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        raw = list(value)
    else:
        return []
    tags: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if text and text not in tags:
            tags.append(text)
    return tags


def _normalize_result(data: Any) -> dict:
    """Liste-Felder eines Ergebnisses beim Laden normalisieren (R7-27).

    Eine Stelle fuer alle Leser: search, status, stats, export und die Hooks
    bekommen nie ``None`` statt einer Liste. Fehlende Felder bleiben fehlend —
    Plaene haben kein ``findings`` und sollen auch keins bekommen.
    """
    if not isinstance(data, dict):
        return {}
    if "tags" in data:
        data["tags"] = _normalize_tags(data.get("tags"))
    for field in ("findings", "sources"):
        if field in data and not isinstance(data[field], list):
            data[field] = _as_item_list(data.get(field))
    return data



# ---------------------------------------------------------------------------
# Validierung
# ---------------------------------------------------------------------------

def _validate_research_id(rid: str) -> str | None:
    """Validiert eine research_id. None = gültig, str = Fehlermeldung."""
    if not rid:
        return "research_id ist erforderlich"
    if "/" in rid or "\\" in rid or ".." in rid:
        return "research_id darf keine Pfad-Trennzeichen enthalten"
    return None


# ---------------------------------------------------------------------------
# Auflistungen
# ---------------------------------------------------------------------------

def _list_results() -> list[dict]:
    """List all completed research results, newest first."""
    results = []
    for f in sorted(RESULTS_DIR.glob("*.json"), reverse=True):
        data = _read_json(f)
        if data:
            results.append({
                "research_id": data.get("id", f.stem),
                "query": data.get("query", ""),
                "status": data.get("status", ""),
                "timestamp": data.get("saved_at", ""),
                "depth": data.get("depth", 0),
                "sources_count": len(data.get("sources", [])),
                "findings_count": len(data.get("findings", [])),
            })
    return results


def _list_orphan_plans() -> list[dict]:
    """List plans that have no matching result (started but never saved)."""
    orphans = []
    for f in sorted(PLANS_DIR.glob("*.json"), reverse=True):
        data = _read_json(f)
        if data:
            rid = data.get("id", f.stem)
            if not (RESULTS_DIR / f"{rid}.json").exists():
                orphans.append({
                    "research_id": rid,
                    "query": data.get("query", ""),
                    "status": data.get("status", "planned"),
                    "depth": data.get("depth", 0),
                    "created_at": data.get("created_at", ""),
                })
    return orphans


# ---------------------------------------------------------------------------
# Response-Wrapper
# ---------------------------------------------------------------------------

def _ok(data: dict) -> str:
    return fmt_ok(data)


def _err(msg: str) -> str:
    return fmt_err(msg)


# ---------------------------------------------------------------------------
# Plan-Follow Integration (lose Kopplung via Registry)
# ---------------------------------------------------------------------------

def _try_create_plan_follow_plan(query: str, research_id: str) -> dict | None:
    """
    Erzeugt einen Plan im plan_follow Plugin via Registry (lose Kopplung).

    Schlägt silent fehl wenn plan_follow nicht geladen ist.
    Wirft keine Exceptions — Fehler werden als dict returned.
    """
    try:
        from scout.shared.registry import registry

        entry = registry.get_entry("plan_create")
        if entry is None:
            return None  # plan_follow nicht geladen

        handler = getattr(entry, "handler", None)
        if not callable(handler):
            return None

        result = handler({
            "goal": f"Recherche: {query}",
            "template": "research",
        })

        if isinstance(result, str):
            return typing.cast(dict, json.loads(result))
        if isinstance(result, dict):
            return result
        return None
    except ImportError:
        return None  # tools.registry nicht verfügbar (z.B. Tests)
    except Exception as e:
        return {"error": str(e)}
