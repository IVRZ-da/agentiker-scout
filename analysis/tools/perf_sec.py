"""Performance, Security and Ask Analysis Tools.

Extracted from analysis_tools.py monolith.

Tools:
  - analysis_performance_tool: Performance-Bottleneck-Analyse
  - analysis_security_tool: Security-Scan mit Error-Handler + Vulnerability-Patterns
  - analysis_ask_tool: KI-gestützte Codebase-Fragen

Importiert Basis-Funktionen aus tools/base.py und Schemas aus tools/schemas.py.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict

from .base import (
    _call_tool,
    _count_completed,
    _degradation,
    _parallel_dispatch,
    _persist_analysis,
    _status_json,
    _validate_and_resolve_path,
    _validate_path,
)

logger = logging.getLogger("analysis")


def _split_findings(value: Any) -> tuple[list, list]:
    """Trennt echte Funde von Fehler-/Status-Antworten eines Sub-Tools.

    Sub-Tools antworten bei Fehlern mit einem Dict wie
    ``{"error": "Unknown tool: ..."}``. ``len()`` darauf zaehlte bisher die
    Schluessel als Schwachstellen (D-10). Fehler-Dicts werden deshalb separat
    zurueckgegeben und im Report unter ``errors`` ausgewiesen.

    R21-C6: Funde und Fehler sind unabhaengig. Vorher gewann ``error`` immer —
    ``{"findings": [...], "error": "x"}`` verwarf die Funde, und ein Dict mit
    ``errors``-Liste lieferte die Fehler nie. Damit war der ``partial``-Zweig
    im Status unerreichbar.
    """
    if isinstance(value, list):
        items: list = []
        errs: list = []
        for entry in value:
            if isinstance(entry, dict) and (
                entry.get("error")
                or str(entry.get("status", "")).lower() in {"error", "failed", "failure"}
            ):
                errs.append(entry)
            else:
                items.append(entry)
        return items, errs
    if isinstance(value, dict):
        items = []
        errs = []
        if value.get("error"):
            errs.append({"error": value["error"]})
        elif str(value.get("status", "")).lower() in {"error", "failed", "failure"}:
            errs.append(value)
        for key in ("findings", "vulnerabilities", "results", "items", "errors"):
            # R21-C6: "errors" ist in der Antwort von code_search_by_error ein
            # FUNDSTELLEN-Container (D-10), keine Fehlerliste — die Eintraege
            # werden deshalb rekursiv getrennt, nicht pauschal als Fehler
            # gezaehlt.
            inner = value.get(key)
            if isinstance(inner, list):
                sub_items, sub_errs = _split_findings(inner)
                items.extend(sub_items)
                errs.extend(sub_errs)
        return items, errs
    if isinstance(value, str):
        return ([value] if value.strip() else []), []
    if value is None:
        return [], []
    # Unerwarteter Typ (z.B. int aus einem kaputten Tool): nicht als Fund
    # zaehlen, aber auch nicht stillschweigend verwerfen.
    return [], [{
        "error": f"unerwarteter Ergebnistyp: {type(value).__name__}"
    }]



# ---------------------------------------------------------------------------
# analysis_performance Tool
# ---------------------------------------------------------------------------


def analysis_performance_tool(args: dict, **kwargs) -> str:
    """Performance-Bottleneck-Analyse."""
    from scout._fmt import fmt_err, fmt_ok

    path = args.get("path", "")
    persist = args.get("persist", True)

    error = _validate_path(path)
    if error:
        return fmt_err(error)

    path_error, resolved_path = _validate_and_resolve_path(path, require_exists=True)
    if path_error:
        return fmt_err(f"{path_error} (path: {path})")
    path = resolved_path

    report: Dict[str, Any] = {"path": path, "sections": {}, "summary": {}}
    # R15-02: die Ausfallwerte VOR dem try setzen. Vorher entstanden sie erst
    # im Erfolgszweig — warf der Dispatch, lieferte .get() None, `None == 0`
    # war False und fmt_ok meldete "ok" fuer einen Totalausfall.
    report["summary"]["sections_completed"] = 0
    report["summary"]["degraded"] = True

    try:
        # R11-02: code_complexity verlangt bei einem Verzeichnis
        # ``directory=true``; ohne das Flag fiel die Sektion bei jedem
        # Verzeichnis-Lauf mit einem Vertragsfehler aus.
        complexity_kwargs: Dict[str, Any] = {"path": path}
        if os.path.isdir(path):
            complexity_kwargs["directory"] = True
        perf_calls = [
            {"key": "complexity", "name": "code_complexity", "kwargs": complexity_kwargs},
            {"key": "hot_paths", "name": "code_hot_paths", "kwargs": {"path": path, "top_n": 10}},
            {"key": "metrics", "name": "code_metrics", "kwargs": {"path": path}},
        ]
        if os.path.isfile(path):
            perf_calls.append({
                "key": "inlay_hints",
                "name": "code_inlay_hints",
                "kwargs": {"path": path},
            })

        report["sections"] = _parallel_dispatch(perf_calls)

        hotspots = []
        complexity_data = report["sections"].get("complexity", {})
        if isinstance(complexity_data, dict):
            rank = complexity_data.get("rank", "")
            score = complexity_data.get("complexity", 0)
            has_rank = rank and rank in ("D", "E")
            has_score = isinstance(score, (int, float)) and score > 15
            if has_rank or has_score:
                hotspots.append(f"Hotspot: complexity={score} (rank={rank})")

        hot_paths = report["sections"].get("hot_paths", {})
        if isinstance(hot_paths, dict):
            top = hot_paths.get("hot_paths", []) or hot_paths.get("paths", [])
            if isinstance(top, list) and top:
                report["findings"] = {"hot_path_count": len(top), "hotspots": hotspots}

        report["summary"]["sections_completed"] = _count_completed(report["sections"])
        # R9-11: Totalausfall sichtbar machen.
        report["summary"]["degraded"] = report["summary"]["sections_completed"] == 0
    except Exception as e:
        logger.warning("performance analysis error: %s", e)
        report["summary"]["error"] = str(e)

    # R15-13: der Key gehoert zum Vertrag, nicht nur zum Erfolgsfall mit
    # Hotspots — Aufrufer lesen data["findings"] unbedingt.
    report.setdefault("findings", {})

    # R16-05/R16-22: Degradationsvertrag auch hier — und ein Teilausfall (1 von
    # 3 Sektionen) ist "partial", nicht "ok".
    sections = report.get("sections") or {}
    degraded_resp = _degradation(report, sections, len(sections), "analysis_performance")

    # D-11: persist war hier ein No-Op (verworfener args.get-Aufruf). Schema
    # verspricht Speicherung, daher wie analysis_deadcode wirklich schreiben.
    if persist:
        # R15-14: ein Lauf ohne Sektion ist ein Ausfall und darf nicht als
        # saubere Analyse in der Historie landen.
        _persist_analysis("performance", report, {
            "path": path,
            "finding_count": report.get("findings", {}).get("hot_path_count", 0),
            "status": ("error" if not sections or report.get("sections_completed") == 0
                       else ("partial" if report.get("degraded") else "ok")),
        })

    if degraded_resp:
        # Auch im Ausfall eine stabile Form: Aufrufer lesen data["findings"].
        return degraded_resp
    return fmt_ok(report)


# ---------------------------------------------------------------------------
# analysis_security Tool
# ---------------------------------------------------------------------------


def analysis_security_tool(args: dict, **kwargs) -> str:
    """Security-Analyse: Orphaned Error Handler + Vulnerability Patterns."""
    from scout._fmt import fmt_err, fmt_ok

    path = args.get("path", "")
    kinds = args.get("kinds", ["all"])
    persist = args.get("persist", True)

    error = _validate_path(path)
    if error:
        return fmt_err(error)

    path_error, resolved_path = _validate_and_resolve_path(path, require_exists=True)
    if path_error:
        return fmt_err(f"{path_error} (path: {path})")
    path = resolved_path

    report: Dict[str, Any] = {
        "path": path,
        "findings": {},
        "summary": {"errors_scanned": 0, "vulnerabilities_found": 0},
    }
    errors: list[Any] = []
    # R19-D2: das Zeitbudget des Aufrufers gilt fuer alle Sektionen; die
    # Shared-Pattern-Sektion bekam es vorher nicht und lief mit 60 s × 4.
    try:
        timeout = int(args.get("timeout") or 60)
    except (TypeError, ValueError):
        timeout = 60
    timeout = max(1, min(300, timeout))
    # R16-05: Status je angeforderter Sektion — "keine Treffer" ist ein
    # Ergebnis, "Sektion kaputt" nicht. Grundlage fuer den Degradationsvertrag.
    section_status: dict[str, Any] = {}

    try:
        if "errors" in kinds or "all" in kinds:
            # R11-03: ``search_by_error`` braucht einen Fehlertext. Ohne
            # ``error``-Argument wurde der Tool-Name ohne Pflichtparameter
            # aufgerufen — die Sektion konnte nie Befunde liefern. Jetzt wird
            # sie uebersprungen *und* das im Report ausgewiesen.
            error_text = str(args.get("error") or "").strip()
            if not error_text:
                errors.append({
                    "error": "errors-Sektion uebersprungen: Parameter 'error' fehlt "
                             "(z.B. error='ImportError')",
                    "skipped": True,
                })
                section_status["orphaned_errors"] = {"status": "skipped"}
            else:
                err_result = _call_tool("code_search_by_error", path=path, error=error_text)
                section_status["orphaned_errors"] = {"status": "ok"}
                if err_result:
                    items, errs = _split_findings(err_result)
                    if errs:
                        # R16-05: ein unerwarteter Ergebnistyp liefert keine
                        # verwertbare Sektion — die zaehlt als ausgefallen.
                        section_status["orphaned_errors"] = {"status": "error"}
                    if items:
                        report["findings"]["orphaned_errors"] = items
                        report["summary"]["errors_scanned"] = len(items)
                    errors.extend(errs)

        if "vulnerabilities" in kinds or "all" in kinds:
            try:
                from scout.shared.registry import registry
                sev_result = registry.dispatch("code_search_by_error", {
                    "path": path,
                    "error": "Vulnerability",
                })
                if sev_result:
                    if isinstance(sev_result, str):
                        sev_result = json.loads(sev_result)
                    items, errs = _split_findings(sev_result)
                    if items:
                        report["findings"]["security_patterns"] = items
                    errors.extend(errs)
                    section_status["security_patterns"] = {"status": "ok"}
            except Exception as e:
                logger.info("security pattern scan skipped: %s", e)
                errors.append({"error": f"security pattern scan failed: {e}"})
                section_status["security_patterns"] = {"status": "error"}

            # Shared Pattern Scans (P3) — Security Patterns.
            # Nur bei vulnerabilities/all: kinds muss den Report bestimmen,
            # sonst kamen bei kinds=["errors"] 99 Zusatzbefunde (D-10).
            try:
                from .base import _run_shared_pattern_scans
                shared = _run_shared_pattern_scans(
                    path=path,
                    kinds=["security"],
                    timeout=timeout,  # R19-D2: Budget des Aufrufers gilt auch hier
                )
                # R15-06: ein kaputter Pattern-Store ist kein "0 Vulnerabilities".
                # Die Signale von R14-10 wurden hier verworfen.
                for _key in ("pattern_store_error", "incomplete", "scan_status"):
                    if shared.get(_key):
                        report["summary"][_key] = shared[_key]
                if shared.get("patterns_scanned") is not None:
                    report["summary"]["patterns_scanned"] = shared["patterns_scanned"]
                if shared.get("pattern_matches"):
                    report["findings"]["shared_patterns"] = shared["pattern_matches"]
                    report["summary"]["shared_patterns_count"] = len(shared["pattern_matches"])
                section_status["shared_patterns"] = {"status": "ok"}
            except Exception as e:
                logger.debug("shared pattern scan skipped: %s", e)
                # R16-05: ein stiller Ausfall war nicht von "keine Treffer"
                # zu unterscheiden.
                errors.append({"error": f"shared pattern scan failed: {e}"})
                section_status["shared_patterns"] = {"status": "error"}

            # code_security_scan Integration (code_intel Plugin)
            try:
                sec_result = _call_tool("code_security_scan", path=path, severity="all")
                if sec_result:
                    if isinstance(sec_result, str):
                        sec_result = json.loads(sec_result)
                    items, errs = _split_findings(sec_result)
                    if items:
                        report["findings"]["vulnerability_scan"] = items
                        report["summary"]["vulnerability_scan_count"] = len(items)
                    errors.extend(errs)
                    # R20-C6: ein Fehler-Dict (Timeout, fehlendes Tool) ist
                    # kein "ok" — sonst liest der Agent eine saubere Sektion,
                    # obwohl vulnerabilities_found nur zufaellig 0 ist.
                    if errs:
                        section_status["vulnerability_scan"] = {
                            "status": "partial" if items else "error"}
                    else:
                        section_status["vulnerability_scan"] = {"status": "ok"}
            except Exception as e:
                logger.debug("code_security_scan skipped: %s", e)
                # R16-05: wichtigster Fall — ohne diesen Eintrag meldete das
                # Tool "ok/0 Vulnerabilities", wenn code_intel fehlte.
                errors.append({"error": f"code_security_scan failed: {e}"})
                section_status["vulnerability_scan"] = {"status": "error"}

        # Nur echte Fundlisten zaehlen; Fehler-Dicts landen in `errors` (D-10).
        report["summary"]["vulnerabilities_found"] = sum(
            len(_split_findings(report["findings"].get(key, []))[0])
            for key in ("orphaned_errors", "security_patterns", "vulnerability_scan",
                        "shared_patterns")
        )
        if errors:
            report["errors"] = errors
    except Exception as e:
        logger.warning("security analysis error: %s", e)
        report["summary"]["error"] = str(e)

    # D-11: persist war ein No-Op (verworfener args.get-Aufruf). Schema
    # verspricht Speicherung, daher wie analysis_deadcode wirklich schreiben.
    # R16-05: jeder Ausfall zaehlt — nicht nur ein kaputter Pattern-Store.
    # R16-20: die Persistenz sieht den Status; vorher stand eine Degradierung
    # als saubere "0 Funde"-Zeile in der Historie.
    # R16-21: die Meldung nennt den tatsaechlichen Grund (Store, Timeout oder
    # ausgefallene Sektion), nicht pauschal den Store.
    store_error = bool(report["summary"].get("pattern_store_error"))
    incomplete = bool(report["summary"].get("incomplete"))
    fatal = report["summary"].get("error")
    # R16-05: ein kaputter Store oder ein Timeout ist eine ausgefallene Sektion,
    # auch wenn alle Scans "ok" meldeten.
    if store_error:
        section_status["pattern_store"] = {"status": "error"}
    if incomplete:
        section_status["pattern_scan"] = {"status": "error"}
    hard_errors = [
        e for e in errors
        if not (isinstance(e, dict) and e.get("skipped"))
    ]
    if hard_errors:
        report["sections_failed"] = [
            str(e.get("error", ""))[:120] for e in hard_errors if isinstance(e, dict)]
    if fatal:
        report["degraded"] = True
        report["degradation_reason"] = "fatal"
        degraded_resp = _status_json(report, "error", f"analysis_security: {fatal}")
    else:
        degraded_resp = _degradation(
            report, section_status, len(section_status), "analysis_security")
        if degraded_resp and (store_error or incomplete):
            # R16-21: den echten Grund nennen, nicht pauschal den Store.
            data = json.loads(degraded_resp)
            data["degradation_reason"] = "pattern_store" if store_error else "scan_timeout"
            data["message"] = (
                "analysis_security: Pattern-Store nicht lesbar — Vulnerability-Zahl unvollstaendig"
                if store_error else
                "analysis_security: Pattern-Scan unvollstaendig (Timeout) — Vulnerability-Zahl unvollstaendig"
            )
            degraded_resp = json.dumps(data, ensure_ascii=False)
    if persist:
        _persist_analysis("security", report, {
            "path": path,
            "finding_count": report["summary"].get("vulnerabilities_found", 0),
            "status": ("error" if fatal else ("partial" if report.get("degraded") else "ok")),
        })

    if degraded_resp:
        return degraded_resp
    return fmt_ok(report)


# ---------------------------------------------------------------------------
# analysis_ask Tool
# ---------------------------------------------------------------------------


def analysis_ask_tool(args: dict, **kwargs) -> str:
    """KI-gestützte Analyse-Frage — kompakte Antwort.

    Sammelt Code-Kontext + Memory-Treffer und gibt eine kurze
    Zusammenfassung zurück (kein voller Data-Dump).
    """
    from scout._fmt import fmt_err, fmt_ok

    question = args.get("question", "")
    path = args.get("path", "")

    if not question.strip():
        return fmt_err("question is required")

    symbol_count = 0
    diag_errors = 0
    diag_warnings = 0
    has_memory = False
    error_hint = ""

    if path:
        error = _validate_path(path)
        if not error:
            path_error, path_resolved = _validate_and_resolve_path(path)
            if not path_error:
                try:
                    ctx_calls = [
                        {"key": "symbols", "name": "code_symbols", "kwargs": {"path": path_resolved}},
                        {"key": "diagnostics", "name": "code_diagnostics", "kwargs": {"path": path_resolved}},
                    ]
                    ctx = _parallel_dispatch(ctx_calls)
                    # Nur relevante Metriken extrahieren, kein Full-Dump
                    syms = ctx.get("symbols", {})
                    if isinstance(syms, dict):
                        symbol_count = len(syms.get("symbols", syms.get("data", [])))
                    elif isinstance(syms, list):
                        symbol_count = len(syms)
                    diag = ctx.get("diagnostics", {})
                    if isinstance(diag, dict):
                        diag_errors = int(diag.get("errors") or 0)
                        # R9-24: ohne "warnings" rechnete der Ausdruck
                        # ``0 or 0 - errors`` und meldete negative Warnungen.
                        warnings_value = diag.get("warnings")
                        if warnings_value is None:
                            total_diag = diag.get("diagnostic_count")
                            if isinstance(total_diag, (int, float)):
                                diag_warnings = max(0, int(total_diag) - diag_errors)
                            else:
                                diag_warnings = 0
                        else:
                            diag_warnings = max(0, int(warnings_value))
                except Exception as e:
                    logger.warning("analysis_ask context collection error: %s", e)

    try:
        from scout.shared.memory import search_memory
        hits = search_memory(question[:200], scope="analysis", limit=3)
        has_memory = bool(hits)
        if has_memory:
            text = " | ".join(str(h.get("content", ""))[:120] for h in hits)
            # Sehr kurze Treffer sind als Hinweis wertlos
            if len(text) > 10:
                error_hint = text[:200]
    except Exception:
        logger.warning("analysis_ask memory search failed", exc_info=True)

    question_short = question[:120]
    parts = [f"📝 {question_short}"]
    if path:
        parts.append(f"📁 {path}")
        parts.append(f"  Symbole: {symbol_count} | Diagnostics: ⚠{diag_warnings} ✗{diag_errors}")
    if has_memory:
        parts.append("🧠 Memory-Kontext vorhanden")
        if error_hint:
            parts.append(f"  → {error_hint}")
    else:
        parts.append("🧠 Kein Memory-Kontext")

    result = {
        "question": question[:200],
        "summary": "\n".join(parts),
        "metrics": {
            "symbol_count": symbol_count,
            "diag_errors": diag_errors,
            "diag_warnings": diag_warnings,
            "has_memory": has_memory,
        },
    }

    return fmt_ok(result)
