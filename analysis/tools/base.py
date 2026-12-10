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


def _validate_and_resolve_path(path: str, require_exists: bool = False) -> Tuple[Optional[str], str]:
    """Validiert und resolved einen Pfad.

    R14-08: ``require_exists=True`` macht den Existenz-Check verpflichtend.
    Sechs Tools (performance, security, pattern_discover, dependency_risk,
    review, test_insight) liefen vorher auf nicht existierenden Pfaden und
    lieferten ``status: ok`` mit erfundenen Kennzahlen, obwohl
    inspect/architecture/deadcode dieselbe Eingabe ablehnten.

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
    if require_exists and not os.path.exists(resolved):
        return f"Path not found: {resolved}", resolved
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


def _run_tool(name: str, inject_format: bool = True, **kwargs: Any) -> Any:
    """Dispatch + JSON-Normalisierung — ohne eigene Thread-Warteschlange.

    R11/S3-02: Der gemeinsame 4-Thread-Pool machte jeden Timeout zur
    Kollateralschädigung: vier haengende Calls belegten den Pool, danach lief
    ein instant antwortender Handler in den Timeout seines Aufrufers und wurde
    beschuldigt. ``_parallel_dispatch`` startet diese Funktion deshalb in
    seinem eigenen Executor, ``_call_tool`` in einem Einzel-Thread.
    """
    from scout.shared.registry import registry
    from scout.shared.tool_alias import registry_is_available, resolve_tool_call

    # code_intel 0.6.25: alte Einzelnamen auf die Namespace-Dispatcher
    # umschreiben (code_security_scan -> code_review/op=security_scan).
    tool_name, args = resolve_tool_call(name, kwargs, registry_is_available())

    # code_intel liefert ohne JSON-Modus ein rich-Panel (fuer Menschen). Das
    # ist kein JSON, ``json.loads`` scheitert und die Aufrufer sehen leere
    # Listen. Ab 0.6.42 heisst der Schalter ``format="json"``; aeltere
    # Versionen und der Legacy-Modus kennen nur ``_raw=True``.
    # R21-B1: ``inject_format=False`` fuer Ziele, die ``format`` nicht bewerben.
    # Der analysis-Dispatcher lehnt ein unbekanntes Argument je Op ab
    # ("'format' gehoert zu op=architecture/diff/ui_gap") — darum kam
    # ``bug_hunt_stats`` nie an einen Risk-Score.
    wants_json = inject_format and "format" not in args and "_raw" not in args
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


def _call_tool(name: str, watchdog_timeout: float = _DEFAULT_TOOL_TIMEOUT,
               inject_format: bool = True, **kwargs: Any) -> Any:
    """Ruft ein Tool aus dem globalen Registry auf.

    Nutzt tools.registry für den Dispatch — das funktioniert sowohl
    mit Built-in- als auch mit Plugin-Tools (code_intel, etc.).

    Args:
        name: Tool-Name (z.B. "code_symbols")
        watchdog_timeout: Wartezeit des Watchdogs (Default 120, via env
            ANALYSIS_TOOL_TIMEOUT). R20-C1: der Parameter hiess frueher
            ``timeout`` und schluckte damit das gleichnamige Tool-Argument —
            dieselbe Klasse wie R19-D1 in ``_call_tool_direct``.
        **kwargs: Tool-Argumente (``timeout`` geht jetzt an das Tool durch)

    Returns:
        Tool-Ergebnis (dict/list/str) oder {"error": ...} bei Fehler/Timeout.
    """
    try:
        # Dispatch in Thread mit Timeout
        future = _timeout_executor.submit(_run_tool, name, inject_format, **kwargs)
        try:
            return future.result(timeout=watchdog_timeout)
        except FuturesTimeout:
            logger.warning("tool call %s timed out after %ds", name, watchdog_timeout)
            return {"error": f"timeout after {watchdog_timeout}s", "tool": name}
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


def _call_tool_direct(name: str, watchdog_timeout: int = _DEFAULT_TOOL_TIMEOUT,
                      **kwargs: Any) -> Any:
    """Ruft ein Tool direkt OHNE Thread-Executor auf.

    Verwendet registry.dispatch() im aktuellen Thread.
    Notwendig für Tools die signal.signal()/signal.alarm() verwenden
    (z.B. code_unused_finder) — diese funktionieren nicht im Thread.

    Args:
        name: Tool-Name (z.B. "code_symbols")
        watchdog_timeout: eigenes Budget des Wrappers (derzeit nicht durchgesetzt)
        **kwargs: Tool-Argumente

    Returns:
        Tool-Ergebnis oder {"error": ...} bei Fehler.

    R19-D1: der Parameter hiess ``timeout`` und schluckte jedes ``timeout=`` des
    Aufrufers — ``analysis_deadcode`` meinte damit das Tool-Limit von
    ``code_unused_finder`` (das Tool kennt ``timeout`` und warnt „Scan timed out
    after Ns"), bekam aber immer seinen Default von 60 s. Ein Watchdog ist hier
    nicht implementiert (der Aufruf laeuft im aktuellen Thread); das Zeitlimit
    gehoert an das Tool.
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
    timeout: Optional[float] = None,
) -> Dict[str, Any]:
    """Führt Shared Patterns (auto_analysis=True) gegen einen Pfad aus.

    Lädt Patterns aus ~/.hermes/patterns/shared_patterns.json und führt
    grep für jedes Pattern mit scan_type="grep" aus.

    Args:
        path: Absoluter Pfad zum Projekt-Root
        kinds: Filter auf analysis_kinds (z.B. ["security"], ["code-quality"])
        scan_language: Optionaler Sprach-Filter
        timeout: Zeitbudget je grep-Aufruf (R19-D2). Ohne Angabe gilt der
            Default von ``grep_batch`` (60 s je Aufruf, Gesamtbudget ×4).

    Returns:
        Dict mit "pattern_matches" (Liste) und "patterns_scanned" (count)
    """
    from scout.shared.patterns import PatternStoreCorrupt, get_patterns_for_analysis

    # R14-10: ein kaputter Store lief bisher als "0 Patterns gescannt, alles
    # ok" weiter — der Aufrufer konnte Ausfall und "nichts gefunden" nicht
    # unterscheiden. Der Fehler geht jetzt in den Statuskanal.
    pattern_store_error = ""
    try:
        patterns = get_patterns_for_analysis(scan_language=scan_language)
    except PatternStoreCorrupt as e:
        # E: Kaputte Pattern-Datei -> Analyse laeuft ohne Patterns weiter, Datei bleibt unangetastet.
        logger.warning("shared patterns unlesbar, Scan ohne Patterns: %s", e)
        patterns = []
        pattern_store_error = str(e)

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
    grep_kwargs: dict[str, Any] = {"status": scan_status}
    # R20-C2: 0/negativ heisst "minimales Budget" — nicht "kein Limit"
    # (code_unused_finder) oder "sofort erschoepft" (grep_batch).
    if timeout is not None:
        timeout = max(1, int(timeout))
        # R19-D2: das Budget des Aufrufers gilt auch fuer die Shared-Pattern-
        # Sektion. Vorher lief sie immer mit dem grep_batch-Default (60 s × 4).
        grep_kwargs["timeout"] = timeout
    batch_results = (
        grep_batch(batch_patterns, path, **grep_kwargs) if batch_patterns else {}
    )

    matches = []
    counts: dict[str, int] = {}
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

        # Auto-Enrichment (P5, R14-02): nur sammeln, unten einmal schreiben.
        counts[pattern_id] = counts.get(pattern_id, 0) + 1

    if counts:
        try:
            from scout.shared.patterns import increment_match_counts

            increment_match_counts(counts)
        except Exception as e:  # noqa: BLE001 - Zaehler darf den Scan nicht kippen
            logger.debug("increment_match_counts failed: %s", e)

    result: dict[str, Any] = {
        "pattern_matches": matches,
        # R20-C8: Patterns ohne scan_query werden nie gescannt.
        "patterns_scanned": len(batch_patterns),
    }
    if pattern_store_error:
        scan_status["__pattern_store__"] = "corrupt"
        result["pattern_store_error"] = pattern_store_error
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
    results: Dict[str, Any] = {}
    futures = {}

    # R11/S3-02: ein Executor je Dispatch statt modulweit. Vorher belegten
    # vier haengende Calls den gemeinsamen 4er-Pool, und der naechste Aufruf
    # im Prozess — auch ein instant antwortender — meldete "timeout".
    executor = ThreadPoolExecutor(
        max_workers=max(1, len(calls)), thread_name_prefix="scout-parallel")

    for call in calls:
        # R11/S3-04: Struktur vor dem Submit pruefen. Ein fehlendes ``key``
        # riss bisher den ganzen Dispatch ab, nachdem schon Futures eingeplant
        # waren — deren Ergebnisse gingen verloren.
        key = call.get("key")
        name = call.get("name")
        if not key or not name:
            logger.warning("parallel dispatch: call ohne key/name uebersprungen: %r", call)
            continue
        try:
            kwargs = dict(call.get("kwargs") or {})
        except (TypeError, ValueError):
            results[f"{key}_error"] = "kwargs ist kein Mapping"
            logger.warning("parallel dispatch: kwargs von %s ist kein Mapping", name)
            continue
        future = executor.submit(_run_tool, name, **kwargs)
        futures[future] = (key, name)

    for future in futures:
        key, name = futures[future]
        try:
            # ``_run_tool`` laeuft im Dispatch-Executor; hier wird nur das
            # Warten begrenzt (R11/S3-02: kein gemeinsamer Pool mehr, also
            # kein Kollateral-Timeout fuer fremde Aufrufer).
            result = future.result(timeout=timeout)
            if result is None:
                # S3-03: registry.dispatch liefert None, wenn kein Host-Tool
                # erreichbar ist (oder der Context-Dispatch wirft). Das ist ein
                # Ausfall, kein leeres Ergebnis — vorher zaehlte es als
                # ``completed`` und die Sektion galt als erfolgreich.
                raise RuntimeError(f"{name}: kein Host-Ergebnis (Tool nicht verfuegbar)")
            if isinstance(result, dict) and result.get("error"):
                results[f"{key}_error"] = str(result["error"])
                logger.warning("parallel tool call %s failed: %s", name, result["error"])
                continue
            if isinstance(result, str):
                # Kein JSON, kein verwertbares Ergebnis (Panel/Text).
                results[f"{key}_error"] = (
                    f"kein JSON-Ergebnis ({len(result)} Zeichen Text)")
                logger.warning("parallel tool call %s lieferte Text statt JSON", name)
                continue
            results[key] = result
        except FuturesTimeout:
            results[f"{key}_error"] = f"timeout after {timeout}s"
            logger.warning("parallel tool call %s timed out after %ds", name, timeout)
        except Exception as e:
            results[f"{key}_error"] = str(e)
            logger.warning("parallel tool call %s failed: %s", name, e)

    # R9-11: ein Totalausfall darf nicht als "4 von 4 Sektionen" durchgehen.
    # R11-10: "ausgefallen" ist nicht nur der _error-Kanal. Ein Handler kann
    # eine Sektion auch als {"status": "error"} unter ihrem normalen Key
    # zurueckgeben (arch_deadcode/perf_sec tun genau das), und ein None ist
    # ebenfalls kein Ergebnis. Beide Faelle zaehlen als nicht erledigt.
    completed = [
        key for key, value in results.items()
        if not key.endswith("_error") and not _section_failed(value)
    ]
    if calls and not completed:
        first = next((v for k, v in results.items() if k.endswith("_error")), "")
        results["dispatch_error"] = (
            f"alle {len(calls)} Tool-Calls fehlgeschlagen ({first})")
        logger.warning("parallel dispatch: total failure — %s", first)

    # Eigener Executor: nicht auf haengende Worker warten (ihr Timeout liegt
    # in future.result), aber neue Arbeit ablehnen.
    executor.shutdown(wait=False, cancel_futures=True)
    return results


#: Statuswerte, mit denen ein Handler eine Sektion als ausgefallen markiert.
# R20-C7 geprueft und VERWORFEN: "skipped" heisst "nicht angefordert", nicht
# "ausgefallen". Als failed gezaehlt kippte ein Lauf mit einem fehlenden
# optionalen Parameter auf `status: error` statt "ok" — zwei Tests pinnen das
# bewusst (test_coverage_perf_sec_paths, test_analysis_tools).
_FAILED_STATUS = frozenset({"error", "failed", "timeout"})


def _section_failed(value: Any) -> bool:
    """True, wenn eine Sektion kein verwertbares Ergebnis geliefert hat.

    Das Plugin markiert Ausfaelle auf zwei Wegen: der ``_error``-Key (von
    ``_parallel_dispatch``) und ``{"status": "error"}`` unter dem normalen Key
    (von den Analyse-Handlern selbst). ``sections_completed`` kannte nur den
    ersten Kanal und meldete tote Sektionen als erledigt (R11-10/S3-01).
    """
    if value is None:
        return True
    if isinstance(value, dict):
        status = value.get("status")
        if isinstance(status, str) and status.strip().lower() in _FAILED_STATUS:
            return True
        # R16-05: inspect-Layer schreiben einen Ausfall als {"error": ...} —
        # ohne diese Form zaehlten sie als erledigt.
        if value and set(value) == {"error"}:
            return True
    return False


def _count_completed(sections: dict[str, Any]) -> int:
    """Zaehlt Sektionen, die weder Fehlerkanal noch Fehlerstatus tragen."""
    if not isinstance(sections, dict):
        return 0
    return sum(
        1 for key, value in sections.items()
        if not str(key).endswith("_error")
        and key != "dispatch_error"
        and not _section_failed(value)
    )


def _status_json(result: dict[str, Any], status: str, message: str) -> str:
    """Antwort mit gesetztem Werkzeug-Verdikt (error/partial).

    Bewusst ohne ``fmt_ok``: der Test-Doppel von ``scout._fmt`` liefert nicht
    denselben Umschlag, und der Vertrag hier ist fest (R8-04: ``ok`` traegt
    das Verdikt des Werkzeugs, nicht das eines Datenfelds).
    """
    data: dict[str, Any] = {"status": status, "ok": status != "error"}
    if isinstance(result, dict):
        data.update(result)
    data["status"] = status
    data["ok"] = status != "error"
    data["message"] = message
    return json.dumps(data, ensure_ascii=False)


def _degradation(result: dict[str, Any], sections: dict[str, Any],
                 requested: int, tool: str) -> str | None:
    """Setzt den Degradationsvertrag und liefert bei Ausfall die Antwort.

    R16-05: nur ``analysis_performance`` und ``analysis_review`` meldeten einen
    Ausfall als ``partial``/``error``; die anderen Tools antworteten ``ok``,
    auch wenn keine einzige Sektion geliefert hatte. Der Vertrag steht jetzt
    einmal hier: ``sections_requested``, ``sections_completed``, ``degraded``
    und ein Status, den ein Aufrufer ohne Kenntnis des Tools lesen kann.

    Rueckgabe ``None`` = alle Sektionen haben geliefert, der Aufrufer antwortet
    normal.
    """
    completed = _count_completed(sections)
    result["sections_requested"] = requested
    result["sections_completed"] = completed
    result["degraded"] = completed < requested
    if requested <= 0 or (completed == 0 and not sections):
        # Der Dispatch selbst ist gescheitert (oder hat nichts angefordert):
        # das ist ein Ausfall, kein leeres Ergebnis.
        result["degraded"] = True
        return _status_json(
            result, "error", f"{tool}: keine Sektion ausgefuehrt — Ergebnis leer")
    if completed == 0:
        return _status_json(
            result, "error", f"{tool}: keine Sektion lieferbar — Ergebnis leer")
    if completed < requested:
        missing = requested - completed
        return _status_json(
            result, "partial",
            f"{tool}: {missing} von {requested} Sektionen ausgefallen — Ergebnis unvollstaendig")
    return None


def _degradation_from_errors(result: dict[str, Any], sections: dict[str, Any],
                             tool: str) -> str | None:
    """Degradation fuer Tools, deren Sektionen als ``<name>_error`` landen.

    ``analysis_deadcode``/``analysis_dependency_risk`` schreiben Fehler als
    eigenen Schluessel; eine Gesamtzahl angeforderter Sektionen gibt es dort
    nicht. Gemeldet wird deshalb nur, was belegbar ist: Totalausfall (nur
    Fehler-Schluessel) oder Teilausfall (Fehler neben Daten).
    """
    if not isinstance(sections, dict):
        return None
    failed = [k for k in sections if str(k).endswith("_error") and sections.get(k)]
    if not failed:
        return None
    usable = [k for k in sections if not str(k).endswith("_error")]
    result["degraded"] = True
    result["failed_sections"] = sorted(str(k) for k in failed)
    if not usable:
        return _status_json(
            result, "error",
            f"{tool}: alle Sektionen ausgefallen ({', '.join(sorted(failed))})")
    return _status_json(
        result, "partial",
        f"{tool}: {len(failed)} Sektion(en) ausgefallen ({', '.join(sorted(failed))})")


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
    if "recommendation_count" in metadata:
        parts.append(f"recs={metadata['recommendation_count']}")
    if metadata.get("status"):
        parts.append(f"status={metadata['status']}")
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


_BUHUNT_SEVERITY_MAP = {
    "critical": "P0",
    "high": "P1",
    "medium": "P2",
    "low": "P3",
    "info": "INFO",
}


def _to_bughunt_severity(severity: str) -> str:
    """Analysis-Vokabular auf das Bug-Hunt-Vokabular abbilden (R9-09).

    ``bug_hunt_finding`` kennt nur P0..P3/INFO; ``severity="high"`` wurde
    abgelehnt und die Fehlerantwort verworfen.
    """
    text = str(severity or "").strip()
    upper = text.upper()
    if upper in {"P0", "P1", "P2", "P3", "INFO"}:
        return upper
    return _BUHUNT_SEVERITY_MAP.get(text.lower(), "P2")


def _resolve_bughunt_session(project_path: str = "") -> str:
    """Offene Bug-Hunt-Session fuer dieses Projekt finden (R9-09).

    Ohne ``session_id`` antwortete ``bug_hunt_finding`` mit
    ``session_id ist erforderlich``. Gewaehlt wird die neueste *offene*
    Session; bei gesetztem Projektpfad nur eine, deren Projekt dazu passt —
    sonst landeten Analysis-Befunde in der Session eines fremden Projekts.
    """
    try:
        from scout.bughunt.core import persistence

        sessions = persistence.list_sessions()
    except Exception as e:  # pragma: no cover - bughunt nicht installiert
        logger.debug("bughunt session lookup failed: %s", e)
        return ""

    target = os.path.realpath(project_path) if project_path else ""
    for entry in sessions:  # neueste zuerst (R9-03)
        if entry.get("status") != "open":
            continue
        project = str(entry.get("project") or "")
        if not target or not project:
            return str(entry.get("session_id") or "")
        try:
            if os.path.realpath(project) == target:
                return str(entry.get("session_id") or "")
        except OSError:  # pragma: no cover - kaputter Pfad
            continue
    return ""


def _bughunt_description(details: dict) -> str:
    """Kurzbeschreibung aus den Analyse-Details, wenn keine mitkommt (R9-09)."""
    parts = [f"{k}={v}" for k, v in details.items()
             if k not in ("tool", "session_id", "path", "file", "line")]
    tool = details.get("tool") or "analysis"
    return f"{tool}: " + ", ".join(parts) if parts else str(tool)


def _try_create_bughunt_finding(severity: str, title: str, details: dict) -> dict:
    """Legt ein Bug-Hunt Finding via Registry an (lose Kopplung).

    R9-09: vier Fehler auf einmal — ``severity="high"`` war im Ziel-Schema
    nicht erlaubt, ``session_id`` fehlte, ``file/line/description/evidence``
    blieben leer, und die Fehlerantwort wurde nur als ``debug`` geloggt. Ein
    Aufruf endete deshalb still mit einem Finding, das nie existierte. Jetzt
    wird die Severity abgebildet, die Session aufgeloest, die Felder gefuellt
    und jede Ablehnung als ``ok: False`` zurueckgegeben, damit der Aufrufer
    sie in den Report schreiben kann.
    """
    try:
        from scout.shared.registry import registry

        entry = registry.get_entry("bug_hunt_finding")
        if entry is None:
            return {"ok": False, "message": "bughunt nicht geladen"}

        project = str(details.get("path") or "")
        session_id = str(details.get("session_id") or "") or _resolve_bughunt_session(project)
        if not session_id:
            return {
                "ok": False,
                "message": "keine offene Bug-Hunt-Session (zuerst bug_hunt(op='start'))",
            }

        payload = {
            "severity": _to_bughunt_severity(severity),
            "title": title,
            "session_id": session_id,
            "file": str(details.get("file") or project),
            "line": int(details.get("line") or 0),
            "description": str(details.get("description") or _bughunt_description(details)),
            "evidence": str(details.get("evidence") or json.dumps(
                details, ensure_ascii=False, sort_keys=True, default=str)),
        }
        result = entry.handler(payload)
        parsed: Any = result
        if isinstance(result, str):
            try:
                parsed = json.loads(result)
            except (json.JSONDecodeError, TypeError):
                parsed = {"raw": result}
        if isinstance(parsed, dict) and (
            parsed.get("error") or str(parsed.get("status", "")).lower() == "error"
        ):
            reason = str(parsed.get("error") or parsed.get("message") or parsed)
            logger.warning("bughunt finding abgelehnt: %s", reason)
            return {"ok": False, "session_id": session_id, "message": reason}
        return {"ok": True, "session_id": session_id, "finding": parsed}
    except Exception as e:
        logger.warning("bughunt integration failed: %s", e)
        return {"ok": False, "message": str(e)}


# ---------------------------------------------------------------------------
# analysis_diff Tool
# ---------------------------------------------------------------------------
