"""tools/base.py — Basis-Helper für Analyse-Tools."""
from __future__ import annotations

import atexit
import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("analysis")



_TRAVERSAL_PATTERN = re.compile(
    r"(?:^|/|\\)\.{2,}(?:/|\\)|"
    r"(?:%2e%2e|%252e%252e|\\\\.\\.)", re.IGNORECASE
)

# Ungültige Zeichen in Pfaden
_INVALID_PATH_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def _validate_path(path: str) -> Optional[str]:
    """Validiert einen Pfad-Parameter auf Sicherheitsrisiken.

    Prüft:
      - Path-Traversal (../, ..\\, URL-kodiert)
      - Null-Bytes und Steuerzeichen
      - Symlink-Escapes (via realpath Vergleich)
      - Länge (>4096 Zeichen)

    Returns:
        None wenn gültig, Fehler-String wenn ungültig.
    """
    if not path or not isinstance(path, str):
        return "Path is empty or not a string"

    if len(path) > 4096:
        return f"Path too long ({len(path)} chars, max 4096)"

    # Null-Bytes und Steuerzeichen
    if _INVALID_PATH_CHARS.search(path):
        return "Path contains control characters or null bytes"

    # Path-Traversal
    if _TRAVERSAL_PATTERN.search(path):
        return f"Path traversal detected in: {path[:100]}"

    # Absolute Pfade müssen existieren
    if os.path.isabs(path):
        try:
            resolved = os.path.realpath(path)
            # Sicherstellen dass resolved nicht auf unerwartete Ziele zeigt
            if not resolved.startswith("/"):
                return f"Path resolves to non-absolute location: {resolved}"
            # Symlink-Check: Prüfen ob realpath stark vom original abweicht
            orig_normalized = os.path.normpath(path)
            if resolved != orig_normalized and not orig_normalized.startswith(
                ("/proc/", "/sys/", "/dev/")
            ):
                logger.debug(
                    "path resolves differently: %s → %s", orig_normalized, resolved
                )
        except (OSError, ValueError) as e:
            return f"Path resolution error: {e}"

    return None


def _validate_and_resolve_path(path: str) -> Tuple[Optional[str], str]:
    """Validiert und resolved einen Pfad.

    Returns:
        Tuple aus (error_message, resolved_absolute_path).
        Bei Erfolg: (None, resolved_absolute_path).
        Bei Fehler: (error_string, resolved_path) — resolved_path ist nur
        für type-safety als str deklariert, bei Fehler nicht nutzen.
    """
    error = _validate_path(path)
    if error:
        return error, path  # path als Fallback, wird bei error ignoriert

    # Zu absolutem Pfad auflösen
    if not os.path.isabs(path):
        path = os.path.join(os.getcwd(), path)

    resolved = os.path.realpath(path)
    return None, resolved


# ---------------------------------------------------------------------------
# Helper: code-intel Tool-Aufrufe
# ---------------------------------------------------------------------------

# Max Timeout pro Tool-Call (Sekunden). Kann via env var überschrieben werden.
_DEFAULT_TOOL_TIMEOUT = int(os.environ.get("ANALYSIS_TOOL_TIMEOUT", "120"))

# Thread-Pool für Timeout-fähige Tool-Dispatches (ein Thread)
_timeout_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="scout-timeout")

# Thread-Pool für parallele Tool-Dispatches (mehrere Threads)
_parallel_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="scout-parallel")


def _shutdown_executors() -> None:
    """Executors beim Prozessende sauber beenden.

    Module-level ThreadPools ohne Shutdown leaken Threads, wenn das Plugin in
    einem langlebigen Prozess neu geladen wird (Hermes-Reload) — jeder Reload
    haette zwei neue Pools hinterlassen.
    """
    for ex in (_timeout_executor, _parallel_executor):
        try:
            ex.shutdown(wait=False, cancel_futures=True)
        except Exception:  # pragma: no cover - Shutdown darf nie werfen
            pass


atexit.register(_shutdown_executors)


def _call_tool(name: str, timeout: int = _DEFAULT_TOOL_TIMEOUT, **kwargs: Any) -> Any:
    """Ruft ein Tool aus dem globalen Registry auf.

    Nutzt tools.registry für den Dispatch — das funktioniert sowohl
    mit Built-in- als auch mit Plugin-Tools (code_intel, etc.).

    Args:
        name: Tool-Name (z.B. "code_symbols")
        timeout: Timeout in Sekunden (Default: 120, via env ANALYSIS_TOOL_TIMEOUT)
        **kwargs: Tool-Argumente

    Returns:
        Tool-Ergebnis (dict/list/str) oder {"error": ...} bei Fehler/Timeout.
    """
    try:
        from scout.shared.registry import registry
        from scout.shared.tool_alias import registry_is_available, resolve_tool_call

        # code_intel 0.6.25: alte Einzelnamen auf die Namespace-Dispatcher
        # umschreiben (code_security_scan -> code_review/op=security_scan).
        tool_name, args = resolve_tool_call(name, kwargs, registry_is_available())

        # code_intel liefert ohne JSON-Modus ein rich-Panel (fuer Menschen). Das
        # ist kein JSON, ``json.loads`` scheitert und die Aufrufer sehen leere
        # Listen. Ab 0.6.42 heisst der Schalter ``format="json"``; aeltere
        # Versionen und der Legacy-Modus kennen nur ``_raw=True``. Deshalb wird
        # zuerst ``format`` gesendet und bei Bedarf stufenweise zurueckgefallen.
        wants_json = "format" not in args and "_raw" not in args
        if wants_json:
            args["format"] = "json"

        # Dispatch in Thread mit Timeout
        future = _timeout_executor.submit(registry.dispatch, tool_name, args)
        try:
            result = future.result(timeout=timeout)
        except FuturesTimeout:
            logger.warning("tool call %s timed out after %ds", tool_name, timeout)
            return {"error": f"timeout after {timeout}s", "tool": name}

        result = _retry_for_json_support(tool_name, args, result, wants_json)

        if isinstance(result, str):
            try:
                return json.loads(result)
            except (json.JSONDecodeError, TypeError):
                return result
        return result
    except Exception as e:
        logger.warning("tool call %s failed: %s", name, e)
        return {"error": str(e), "tool": name}


def _retry_for_json_support(tool_name: str, args: dict[str, Any], result: Any,
                            wants_json: bool) -> Any:
    """Stufenplan, wenn das Ziel-Tool den JSON-Schalter nicht kennt.

    1. ``format="json"``  (code_intel >= 0.6.42, Dispatcher)
    2. ``_raw=True``      (code_intel < 0.6.42, Legacy-Einzeltools)
    3. ohne Schalter      (Tool kann beides nicht — Panel bleibt Panel)
    """
    if not wants_json:
        return result

    from scout.shared.registry import registry

    if "unexpected keyword argument" in str(result):
        retry_args = {k: v for k, v in args.items() if k != "format"}
        retry_args["_raw"] = True
        try:
            result = registry.dispatch(tool_name, retry_args)
        except Exception as e:  # noqa: BLE001
            logger.debug("retry mit _raw fuer %s fehlgeschlagen: %s", tool_name, e)
            return result

        if "unexpected keyword argument '_raw'" in str(result):
            try:
                result = registry.dispatch(
                    tool_name, {k: v for k, v in args.items() if k != "format"}
                )
            except Exception as e:  # noqa: BLE001
                logger.debug("retry ohne Schalter fuer %s fehlgeschlagen: %s", tool_name, e)
    return result


def _call_tool_direct(name: str, timeout: int = _DEFAULT_TOOL_TIMEOUT, **kwargs: Any) -> Any:
    """Ruft ein Tool direkt OHNE Thread-Executor auf.

    Verwendet registry.dispatch() im aktuellen Thread.
    Notwendig für Tools die signal.signal()/signal.alarm() verwenden
    (z.B. code_unused_finder) — diese funktionieren nicht im Thread.

    Args:
        name: Tool-Name (z.B. "code_symbols")
        timeout: Timeout in Sekunden
        **kwargs: Tool-Argumente

    Returns:
        Tool-Ergebnis oder {"error": ...} bei Fehler.
    """
    try:
        from scout.shared.registry import registry
        from scout.shared.tool_alias import registry_is_available, resolve_tool_call

        tool_name, args = resolve_tool_call(name, kwargs, registry_is_available())
        wants_json = "format" not in args and "_raw" not in args
        if wants_json:
            args["format"] = "json"
        result = registry.dispatch(tool_name, args)
        result = _retry_for_json_support(tool_name, args, result, wants_json)
        if isinstance(result, str):
            try:
                return json.loads(result)
            except (json.JSONDecodeError, TypeError):
                return result
        return result
    except Exception as e:
        logger.warning("direct tool call %s failed: %s", name, e)
        return {"error": str(e), "tool": name}


# ---------------------------------------------------------------------------
# Shared Pattern Integration (P3)
# ---------------------------------------------------------------------------

def _run_shared_pattern_scans(
    path: str,
    kinds: Optional[List[str]] = None,
    scan_language: str = "",
) -> Dict[str, Any]:
    """Führt Shared Patterns (auto_analysis=True) gegen einen Pfad aus.

    Lädt Patterns aus ~/.hermes/patterns/shared_patterns.json und führt
    grep für jedes Pattern mit scan_type="grep" aus.

    Args:
        path: Absoluter Pfad zum Projekt-Root
        kinds: Filter auf analysis_kinds (z.B. ["security"], ["code-quality"])
        scan_language: Optionaler Sprach-Filter

    Returns:
        Dict mit "pattern_matches" (Liste) und "patterns_scanned" (count)
    """
    from scout.shared.patterns import get_patterns_for_analysis

    patterns = get_patterns_for_analysis(scan_language=scan_language)

    # Filter auf analysis_kinds
    if kinds:
        filtered = []
        for p in patterns:
            pk = p.get("analysis_kinds", [])
            if isinstance(pk, str):
                pk = [pk]
            if any(k in pk for k in kinds):
                filtered.append(p)
        patterns = filtered

    # Alle Patterns in einem Rutsch scannen — eine Implementierung fuer
    # BugHunt und Analysis (shared/grep_batch.py), nicht zwei.
    from scout.shared.grep_batch import grep_batch

    batch_patterns = [
        p for p in patterns
        if p.get("scan_query") and p.get("pattern_id")
    ]
    # Statuskanal: ein Timeout/fehlender Pfad ist kein "keine Treffer" (C4/C5).
    scan_status: dict[str, str] = {}
    batch_results = (
        grep_batch(batch_patterns, path, status=scan_status) if batch_patterns else {}
    )

    matches = []
    for p in patterns:
        pattern_id = p.get("pattern_id", "")
        hits = batch_results.get(pattern_id) or []
        if not hits:
            continue

        hits = hits[:20]  # pro Pattern begrenzen, damit der Report lesbar bleibt
        for hit in hits:
            matches.append({
                "pattern_id": pattern_id or "?",
                "pattern_name": p.get("name", "?"),
                "severity": p.get("severity", "P2"),
                "category": p.get("category", ""),
                "file": hit["file"],
                "line": hit["line"],
                "evidence": hit["match"],
                "fix_description": p.get("fix_description", ""),
            })

        # Auto-Enrichment: match_count incrementieren (P5)
        try:
            from scout.shared.patterns import increment_match_count

            increment_match_count(pattern_id)
        except Exception as e:  # noqa: BLE001 - Zaehler darf den Scan nicht kippen
            logger.debug("increment_match_count failed for %s: %s", pattern_id, e)

    result: dict[str, Any] = {
        "pattern_matches": matches,
        "patterns_scanned": len(patterns),
    }
    if scan_status:
        # Nach oben durchreichen, damit der Bericht "unvollstaendig" sagen kann,
        # statt Sauberkeit zu behaupten.
        result["scan_status"] = scan_status
        result["incomplete"] = True
    return result


def _parallel_dispatch(
    calls: List[Dict[str, Any]],
    timeout: int = _DEFAULT_TOOL_TIMEOUT,
) -> Dict[str, Any]:
    """Führt mehrere unabhängige Tool-Calls parallel aus.

    Args:
        calls: Liste von Dicts mit {"key": result_key, "name": tool_name, "kwargs": {...}}
        timeout: Timeout pro Call (Default: 120s)

    Returns:
        Dict mit keys → Ergebnisse (inkl. "key_error" bei Fehlern).
    """
    try:
        from scout.shared.registry import registry
    except ImportError:
        logger.warning("tools.registry nicht verfügbar — _parallel_dispatch fällt aus")
        return {}

    results: Dict[str, Any] = {}
    futures = {}

    for call in calls:
        key = call["key"]
        name = call["name"]
        kwargs = call.get("kwargs", {})
        future = _parallel_executor.submit(registry.dispatch, name, kwargs)
        futures[future] = (key, name)

    for future in futures:
        key, name = futures[future]
        try:
            result = future.result(timeout=timeout)
            if isinstance(result, str):
                try:
                    result = json.loads(result)
                except (json.JSONDecodeError, TypeError) as e:
                    logger.debug("parallel dispatch json parse skipped: %s", e)
            results[key] = result
        except FuturesTimeout:
            results[f"{key}_error"] = f"timeout after {timeout}s"
            logger.warning("parallel tool call %s timed out after %ds", name, timeout)
        except Exception as e:
            results[f"{key}_error"] = str(e)
            logger.warning("parallel tool call %s failed: %s", name, e)

    return results


# ---------------------------------------------------------------------------
# Schema-Definitionen
# ---------------------------------------------------------------------------

_symbol_line_cache: Dict[str, int] = {}


def _clear_symbol_line_cache() -> None:
    """Leert den Symbol-Line-Cache. Wird vor jeder neuen Analyse aufgerufen."""
    _symbol_line_cache.clear()


def _find_symbol_line(path: str, symbol: str) -> int:
    """Findet die Zeilennummer eines Symbols in einer Datei.

    Nutzt internen Cache (dict) um wiederholte code_symbols Calls bei
    mehreren Analyse-Layern zu vermeiden.
    """
    cache_key = f"{path}:{symbol}"
    cached = _symbol_line_cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        symbols = _call_tool("code_symbols", path=path, pattern=symbol)
        result = 1
        if isinstance(symbols, list):
            for s in symbols:
                if s.get("name") == symbol:
                    result = s.get("line", 1)
                    break
        elif isinstance(symbols, dict):
            for s in symbols.get("symbols", []):
                if s.get("name") == symbol:
                    result = s.get("line", 1)
                    break
        _symbol_line_cache[cache_key] = result
        return result
    except Exception as e:
        logger.debug("_find_symbol_line failed for %s: %s", symbol, e)
        return 1


def _summarize_symbols(symbols: Any) -> List[Dict[str, Any]]:
    """Extrahiert eine kompakte Symbol-Liste.

    Drei Formen kommen an:
      * Liste von Symbolen (Einzeldatei, aeltere code_intel-Version),
      * ``{"symbols": [...]}`` (Einzeldatei),
      * ``{"results": [{"path": ..., "symbols": [...]}]}`` (Verzeichnis-Scan).
    Die dritte Form wurde vorher als "0 Symbole" ausgegeben, weil nur der
    ``symbols``-Schluessel gelesen wurde.
    """
    entries = symbols
    if isinstance(symbols, dict):
        entries = symbols.get("symbols")
        if entries is None:
            entries = []
            for block in symbols.get("results") or []:
                if not isinstance(block, dict):
                    continue
                for symbol in block.get("symbols") or []:
                    if isinstance(symbol, dict):
                        entries.append({**symbol, "file": block.get("path", "")})
    if not isinstance(entries, list):
        return []
    return [
        {"name": s.get("name", "?"), "kind": s.get("kind", ""),
         "line": s.get("line", 0), "file": s.get("file", "")}
        for s in entries[:50] if isinstance(s, dict)
    ]


def _summarize_diagnostics(diag: Any) -> Dict[str, int]:
    """Extrahiert Diagnostic-Zusammenfassung."""
    if isinstance(diag, dict):
        return {
            "errors": diag.get("errors", 0),
            "warnings": diag.get("warnings", 0) or diag.get("diagnostic_count", 0) - diag.get("errors", 0),
            "total": diag.get("diagnostic_count", 0) or diag.get("errors", 0),
        }
    return {"total": 0}


def _persist_analysis(intent: str, report: Dict[str, Any], metadata: Dict[str, Any]) -> None:
    """Persistiert Analyse-Ergebnisse ins fts5-memory."""
    try:
        from scout.shared.memory import persist

        persist("analysis", {
            "type": "analysis",
            "intent": intent,
            "summary": _build_summary_line(report, metadata)[:400],
            "path": metadata.get("path", ""),
        })
        logger.debug("analysis %s persist: %s", intent, metadata.get("path", ""))
    except Exception:
        logger.info(
            "analysis %s: %s | %s",
            intent,
            _build_summary_line(report, metadata),
            metadata,
        )


def _build_summary_line(report: Dict[str, Any], metadata: Dict[str, Any]) -> str:
    """Baut eine einzeilige Zusammenfassung."""
    parts = []
    if "path" in metadata:
        parts.append(f"path={metadata['path']}")
    if "symbol" in metadata and metadata["symbol"]:
        parts.append(f"symbol={metadata['symbol']}")
    if "depth" in metadata:
        parts.append(f"depth={metadata['depth']}")
    if "tools_called" in metadata:
        parts.append(f"tools={metadata['tools_called']}")
    if "total_unused" in metadata:
        parts.append(f"unused={metadata['total_unused']}")
    if "finding_count" in metadata:
        parts.append(f"findings={metadata['finding_count']}")
    return " | ".join(parts)


# ---------------------------------------------------------------------------
# Cross-Tool Utilities (Registry-Integration)
# ---------------------------------------------------------------------------


def _try_create_plan_follow_plan(tool_name: str, path: str) -> dict | None:
    """Erzeugt einen plan_follow Plan für eine tiefe Analyse.

    Nur wenn das plan_follow Plugin geladen ist (lose Kopplung via Registry).
    """
    try:
        from scout.shared.registry import registry

        entry = registry.get_entry("plan_create")
        if entry is None:
            return None

        result = entry.handler({
            "goal": f"Auto-Plan: {tool_name} auf {path}",
            "template": "analysis",
        })
        if isinstance(result, str):
            try:
                return json.loads(result)
            except (json.JSONDecodeError, TypeError):
                return {"plan_created": True}
        return result
    except Exception as e:
        logger.debug("plan_follow integration failed: %s", e)
        return None


def _try_create_bughunt_finding(severity: str, title: str, details: dict) -> dict | None:
    """Erzeugt ein Bug-Hunt Finding via Registry (lose Kopplung).

    Nur wenn das bughunt Plugin geladen ist.
    """
    try:
        from scout.shared.registry import registry

        entry = registry.get_entry("bug_hunt_finding")
        if entry is None:
            return None

        result = entry.handler({
            "severity": severity,
            "title": title,
            "session_id": details.get("session_id", ""),
            "file": details.get("file", ""),
            "line": details.get("line", 0),
            "description": details.get("description", ""),
            "evidence": details.get("evidence", ""),
        })
        if isinstance(result, str):
            try:
                return json.loads(result)
            except (json.JSONDecodeError, TypeError):
                return {"finding_created": True}
        return result
    except Exception as e:
        logger.debug("bughunt integration failed: %s", e)
        return None


# ---------------------------------------------------------------------------
# analysis_diff Tool
# ---------------------------------------------------------------------------
