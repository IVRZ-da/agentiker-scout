"""diff_trend_watch.py — analysis_diff/trend/watch Tool-Handler.

Extracted from analysis_tools.py (Phase C) for modularity.
Enthält Diff-Vergleichs-, Trend-Analyse- und Watch-Tools.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Dict, List

from scout._fmt import fmt_err, fmt_ok

from .base import _degradation, _validate_and_resolve_path
from .intents import TREND_INTENTS

logger = logging.getLogger("analysis")


# ---------------------------------------------------------------------------
# analysis_diff Tool
# ---------------------------------------------------------------------------


def _diff_value(key: str, val_a: Any, val_b: Any) -> Dict[str, Any]:
    """Vergleicht zwei Werte und gibt einen Diff-Eintrag zurück."""
    if val_a == val_b:
        return {"status": "unchanged", "key": key, "value": val_a}
    return {
        "status": "changed",
        "key": key,
        "before": val_a,
        "after": val_b,
    }


def _diff_dicts(dict_a: Dict, dict_b: Dict, prefix: str = "") -> List[Dict[str, Any]]:
    """Vergleicht zwei Dictionaries rekursiv."""
    changes = []
    all_keys = set(dict_a.keys()) | set(dict_b.keys())

    for key in sorted(all_keys):
        full_key = f"{prefix}.{key}" if prefix else key
        va = dict_a.get(key)
        vb = dict_b.get(key)

        if key not in dict_a:
            changes.append({"status": "added", "key": full_key, "value": vb})
        elif key not in dict_b:
            changes.append({"status": "removed", "key": full_key, "value": va})
        else:
            changes.extend(_diff_any(full_key, va, vb))

    return changes


def _item_key(item: Any) -> str:
    """Stabile Identitaet eines Listeneintrags fuer den Diff (R9-06)."""
    if isinstance(item, dict):
        for key in ("id", "finding_id", "pattern_id", "symbol", "path", "name", "key"):
            value = item.get(key)
            if value not in (None, ""):
                return f"{key}={value}"
    return json.dumps(item, sort_keys=True, ensure_ascii=False, default=str)


def _diff_lists(list_a: List, list_b: List, prefix: str) -> List[Dict[str, Any]]:
    """Vergleicht zwei Listen elementweise.

    R9-06: ``analysis_report`` liefert ``findings`` als **Liste**; der Diff
    rief ``.keys()`` darauf und starb mit ``AttributeError: 'list' object has
    no attribute 'keys'``. Eintraege werden ueber ``id``/``name``/... gepaart —
    ein Index-Vergleich wuerde bei einem eingefuegten Befund alles danach als
    geaendert melden.
    """
    by_a = {_item_key(item): item for item in list_a}
    by_b = {_item_key(item): item for item in list_b}
    changes: List[Dict[str, Any]] = []
    for key in sorted(set(by_a) | set(by_b)):
        full_key = f"{prefix}[{key}]"
        if key not in by_a:
            changes.append({"status": "added", "key": full_key, "value": by_b[key]})
        elif key not in by_b:
            changes.append({"status": "removed", "key": full_key, "value": by_a[key]})
        else:
            changes.extend(_diff_any(full_key, by_a[key], by_b[key]))
    return changes


def _diff_any(prefix: str, va: Any, vb: Any) -> List[Dict[str, Any]]:
    """Dispatch auf Dict-, Listen- oder Skalar-Vergleich (R9-06)."""
    if isinstance(va, dict) and isinstance(vb, dict):
        return _diff_dicts(va, vb, prefix)
    if isinstance(va, list) and isinstance(vb, list):
        return _diff_lists(va, vb, prefix)
    if va == vb:
        return []
    return [_diff_value(prefix, va, vb)]


def _render_diff_text(result: Dict[str, Any]) -> str:
    """Menschenlesbare Zeilenform eines Diff-Ergebnisses (D-18).

    ``format=text`` war wirkungslos: beide Enum-Werte lieferten dieselbe
    Struktur. Statt das Feld zu entfernen, rendert der Textpfad die
    Aenderungen als Zeilen — die Struktur bleibt daneben erhalten, damit
    bestehende Leser von ``changes``/``summary`` nicht brechen.
    """
    marks = {"added": "+", "removed": "-", "changed": "~", "unchanged": "="}
    summary = result.get("summary") or {}
    lines = [f"analysis_diff: {result.get('scope', '')}".rstrip()]
    lines.append(
        "  {} differences: {} changed, {} added, {} removed, {} unchanged".format(
            summary.get("total_differences", 0),
            summary.get("changed", 0),
            summary.get("added", 0),
            summary.get("removed", 0),
            summary.get("unchanged", 0),
        )
    )
    for change in result.get("changes", []):
        status = change.get("status")
        key = change.get("key")
        if status == "changed":
            lines.append(f"  ~ {key}: {change.get('before')!r} -> {change.get('after')!r}")
        else:
            lines.append(f"  {marks.get(status, '?')} {key}: {change.get('value')!r}")
    return "\n".join(lines)


def analysis_diff_tool(args: dict, **kwargs) -> str:
    """Vergleicht zwei Analyse-Ergebnisse und zeigt Unterschiede."""
    report_a = args.get("report_a", {})
    report_b = args.get("report_b", {})
    scope = args.get("scope", "")
    # D-18: Das Enum wirkt jetzt. Unbekannte/fehlende Werte fallen auf den
    # Default zurueck, den auch das Schema bewirbt.
    fmt = str(args.get("format") or "text").strip().lower()
    if fmt not in ("text", "json"):
        fmt = "text"

    if not report_a or not report_b:
        return fmt_err("Both report_a and report_b are required")

    # R8-D-12: Der Aufrufer schickt die Reports oft als JSON-String (Ergebnis
    # eines vorherigen analysis_*-Calls). Ohne Parsen starb der Handler an
    # `str.items()`/`str.get()`.
    from .graph_patterns import _coerce_report

    report_a, err_a = _coerce_report(report_a)
    report_b, err_b = _coerce_report(report_b)
    if report_a is None or report_b is None or err_a or err_b:
        return fmt_err(err_a or err_b or "report fehlt")

    diff_result: Dict[str, Any] = {
        "tool": "analysis_diff",
        "scope": scope or f"{report_a.get('tool', '?')} vs {report_b.get('tool', '?')}",
        "format": fmt,
        "changes": [],
        "summary": {},
    }

    # Top-Level Eigenschaften vergleichen
    for key in ("tool", "path", "depth", "symbol"):
        if key in report_a or key in report_b:
            diff_result["changes"].append(_diff_value(
                key,
                report_a.get(key),
                report_b.get(key),
            ))

    # Summary vergleichen
    summary_a = report_a.get("summary", {})
    summary_b = report_b.get("summary", {})
    if summary_a or summary_b:
        diff_result["changes"].extend(_diff_dicts(
            summary_a, summary_b, "summary"
        ))

    # Findings vergleichen (für architecure/deadcode/report)
    findings_a = report_a.get("findings", {}) or report_a.get("sections", {})
    findings_b = report_b.get("findings", {}) or report_b.get("sections", {})
    if findings_a or findings_b:
        diff_result["changes"].extend(_diff_any("findings", findings_a, findings_b))

    # Layers vergleichen (für inspect)
    layers_a = report_a.get("layers", {})
    layers_b = report_b.get("layers", {})
    if layers_a or layers_b:
        diff_result["changes"].extend(_diff_any("layers", layers_a, layers_b))

    # Alle anderen Top-Level Keys vergleichen (added/removed)
    compared_keys = {"tool", "path", "depth", "symbol", "summary", "findings", "sections", "layers"}
    other_keys = set(report_a.keys()) | set(report_b.keys())
    other_keys -= compared_keys
    if other_keys:
        other_a = {k: report_a.get(k) for k in other_keys if k in report_a}
        other_b = {k: report_b.get(k) for k in other_keys if k in report_b}
        diff_result["changes"].extend(_diff_dicts(other_a, other_b, ""))

    # Summary bauen
    changed = [c for c in diff_result["changes"] if c["status"] == "changed"]
    added = [c for c in diff_result["changes"] if c["status"] == "added"]
    removed = [c for c in diff_result["changes"] if c["status"] == "removed"]
    diff_result["summary"] = {
        "total_differences": len(diff_result["changes"]),
        "changed": len(changed),
        "added": len(added),
        "removed": len(removed),
        "unchanged": len([c for c in diff_result["changes"] if c["status"] == "unchanged"]),
    }

    # Persistieren (via Log — das sind temporäre Vergleiche)
    logger.info(
        "analysis diff: %s | %d differences (%d changed, %d added, %d removed)",
        diff_result["scope"],
        diff_result["summary"]["total_differences"],
        diff_result["summary"]["changed"],
        diff_result["summary"]["added"],
        diff_result["summary"]["removed"],
    )

    # D-18: format wirkt — text bekommt zusaetzlich die Zeilenform, json
    # bleibt reine Struktur (kein gespiegeltes Textfeld).
    if fmt == "text":
        diff_result["text"] = _render_diff_text(diff_result)
    else:
        diff_result.pop("text", None)

    return fmt_ok(diff_result)


# ---------------------------------------------------------------------------
# analysis_trend Tool
# ---------------------------------------------------------------------------


_TREND_INTENTS: tuple[str, ...] = TREND_INTENTS


def _declared_intent(hit: Any) -> str:
    """Intent, den ein Memory-Treffer selbst deklariert ("" = keiner).

    M1 (0.6.33): Der gespeicherte Content ist JSON (``{"intent": "code", …}``)
    oder ein Freitext mit ``intent=code``. Der alte Filter prueft nur
    ``intent=code`` im Text und verwarf damit JEDEN JSON-Treffer — die
    gefilterte Historie war leer, obwohl Treffer existierten.
    """
    if isinstance(hit, dict):
        declared = str(hit.get("intent", "") or "").strip()
        if declared:
            return declared
        body = hit.get("content", "")
    else:
        body = hit
    if not isinstance(body, str):
        body = str(body or "")
    try:
        parsed = json.loads(body)
    except Exception:
        parsed = None
    if isinstance(parsed, dict):
        declared = str(parsed.get("intent", "") or "").strip()
        if declared:
            return declared
    match = (re.search(r'"intent"\s*:\s*"([^"]+)"', body)
             or re.search(r"\bintent\s*[=:]\s*([A-Za-z_][\w.-]*)", body))
    return match.group(1).strip() if match else ""


def _hit_matches_intent(hit: Any, intent: str) -> bool:
    """True, wenn ein Memory-Treffer zum Intent passt (D-19, M1).

    Die Suche ist Volltext; Treffer tragen den Intent nicht immer als Feld.
    Deklariert ein Treffer seinen Intent, wird hart gefiltert. Fehlt die
    Angabe, bleibt der Treffer erhalten — ein Textfilter darf Historie nicht
    stillschweigend wegwerfen.
    """
    if not intent:
        return True
    declared = _declared_intent(hit)
    return True if not declared else declared == intent


def analysis_trend_tool(args: dict, **kwargs) -> str:
    """Trend-Analyse über die Analyse-Historie im fts5-memory."""
    scope = args.get("scope", "")
    # D-19: intent kommt aus dem Schema-Enum. Unbekannte Werte werden
    # ABGELEHNT (nicht auf "unknown" normalisiert): ein Tippfehler soll
    # sichtbar scheitern, statt still eine leere/"falsche" Historie zu
    # liefern. Die Fehlermeldung nennt die erlaubten Werte.
    intent = str(args.get("intent", "") or "").strip()
    if intent not in _TREND_INTENTS:
        return fmt_err(
            f"Unbekannter intent {intent!r}. Erlaubt: "
            + ", ".join(repr(v) for v in _TREND_INTENTS)
        )
    days = min(args.get("days", 30), 365)

    report: Dict[str, Any] = {
        "tool": "analysis_trend",
        "scope": scope or "all",
        "intent": intent or "all",
        "days": days,
        "trends": {},
        "summary": {},
    }

    # Analyse-Historie aus dem fts5-memory
    try:
        from scout.shared.memory import search_memory

        query_parts = ["analysis"]
        if intent:
            query_parts.append(f"intent={intent}")
        if scope:
            query_parts.append(scope)

        hits = search_memory(" ".join(query_parts), scope="analysis", limit=10)

        # D-19: der validierte Intent wirkt auch auf die Trefferliste.
        if hits and intent:
            hits = [h for h in hits if _hit_matches_intent(h, intent)]

        if hits:
            report["raw_history"] = " | ".join(
                str(h.get("content", ""))[:120] for h in hits)[:500]
        elif intent:
            # R9-25: "keine Historie" war gelogen, wenn Treffer existierten und
            # nur der Intent-Filter sie aussortierte.
            report["warning"] = (
                f"keine Treffer für intent={intent!r} — die Analyse-Historie enthält "
                "Einträge mit anderem Intent"
            )
        else:
            report["warning"] = "Keine Analyse-Historie im fts5-memory"

    except Exception as e:
        report["warning"] = f"Memory-Suche fehlgeschlagen: {e}"

    report["summary"] = {
        "history_available": "raw_history" in report,
        "note": "Full trend analysis requires multiple analysis_inspect/deadcode runs over time.",
    }

    return fmt_ok(report)


# ---------------------------------------------------------------------------
# analysis_watch Tool
# ---------------------------------------------------------------------------


_WATCH_ACTIONS: tuple[str, ...] = ("create", "list", "remove")


def analysis_watch_tool(args: dict, **kwargs) -> str:
    """Erstellt oder verwaltet Analyse-Cron-Jobs."""
    path = args.get("path", "")
    frequency = args.get("frequency", "daily")
    depth = min(args.get("depth", 2), 5)
    action = str(args.get("action") or "create").strip()
    name = args.get("name", "")

    # D-21: vorher fiel JEDE unbekannte action in den create-Zweig und legte
    # einen Watch an (bzw. scheiterte an "Path is empty"). Jetzt ist der
    # Fehler explizit und nennt die erlaubten Werte.
    if action not in _WATCH_ACTIONS:
        return fmt_err(
            f"Unbekannte action {action!r}. Erlaubt: "
            + ", ".join(repr(a) for a in _WATCH_ACTIONS)
        )

    # `list` und `remove` arbeiten ohne Pfad — die Pfad-Validierung lief vorher
    # zuerst und liess beide Aktionen mit "Path is empty" scheitern.
    if action == "list":
        return fmt_ok({
            "tool": "analysis_watch",
            "action": "list",
            "note": "Use `hermes cron list` to see active analysis watches.",
        })

    if action == "remove":
        if not name:
            return fmt_err("name is required for remove action")
        return fmt_ok({
            "tool": "analysis_watch",
            "action": "remove",
            "name": name,
            "note": f"Use `hermes cron remove {name}` to stop the watch.",
        })

    # Path-Validierung (nur noch fuer action=create)
    path_error, resolved_path = _validate_and_resolve_path(path)
    if path_error:
        return fmt_err(f"{path_error} (path: {path})")
    if not os.path.exists(resolved_path):
        return fmt_err(f"Path not found: {resolved_path}")

    # Map frequency to cron schedule
    schedule_map = {
        "hourly": "0 * * * *",
        "daily": "0 6 * * *",
        "weekly": "0 6 * * 1",
    }
    schedule = schedule_map.get(frequency, frequency)

    # Generate watch name
    watch_name = name or f"analysis-watch-{os.path.basename(path)}"

    watch_plan = {
        "tool": "analysis_watch",
        "action": "create",
        "name": watch_name,
        "path": resolved_path,
        "frequency": frequency,
        "schedule": schedule,
        "depth": depth,
        "status": "planned",
        "setup_instructions": (
            f"To create this watch, run:\n"
            f"  hermes cron create --name '{watch_name}' "
            f"--schedule '{schedule}' "
            f"--prompt 'Run analysis_inspect on {resolved_path} at depth {depth} "
            f"and report any significant changes.'"
        ),
    }

    return fmt_ok(watch_plan)


# ---------------------------------------------------------------------------
# analysis_diff_analysis Tool
# ---------------------------------------------------------------------------


def analysis_diff_analysis_tool(args: dict, **kwargs) -> str:
    """Git-Diff mit Impact-Analyse zwischen zwei Refs.

    Nutzt code_diff_analysis + code_impact + code_git_diff_file.
    """
    from .base import _call_tool

    path = args.get("path", "")
    base = args.get("base", "main")
    head = args.get("head", "HEAD")
    max_files = min(args.get("max_files", 5), 20)

    path_error, resolved_path = _validate_and_resolve_path(path)
    if path_error:
        return fmt_err(f"{path_error} (path: {path})")
    path = resolved_path

    if not os.path.isdir(path):
        return fmt_err(f"Not a directory: {path}")

    result: dict[str, Any] = {
        "path": path,
        "base": base,
        "head": head,
        "sections": {},
    }

    # 1. code_diff_analysis
    try:
        diff = _call_tool("code_diff_analysis", path=path, base=base, head=head, max_files=max_files)
        if diff and isinstance(diff, dict):
            result["sections"]["diff_overview"] = {
                k: diff.get(k) for k in
                ("changed_files", "insertions", "deletions", "changed_functions")
                if k in diff
            }
            # Changed functions + complexity delta
            funcs = diff.get("changed_functions", diff.get("functions", []))
            if isinstance(funcs, list):
                result["sections"]["changed_functions"] = [
                    {"name": f.get("name", "?"), "complexity_delta": f.get("complexity_delta", 0)}
                    for f in funcs[:max_files]
                ]
    except Exception as e:
        logger.debug("code_diff_analysis skipped: %s", e)
        result["sections"]["diff_overview_error"] = str(e)

    # 2. Uncommitted diff
    try:
        dirty = _call_tool("code_git_diff_file", path=path)
        if dirty and isinstance(dirty, dict):
            result["sections"]["uncommitted"] = {
                "files_changed": dirty.get("changed_files", dirty.get("summary", {}).get("files", 0)),
                "diff_present": bool(dirty.get("diff", "")),
            }
    except Exception as e:
        logger.debug("code_git_diff_file skipped: %s", e)
        result["sections"]["uncommitted_error"] = str(e)

    parts = [f"📊 Diff-Analyse: {base} → {head}"]
    overview = result.get("sections", {}).get("diff_overview", {})
    if overview:
        parts.append(f"  {overview.get('changed_files', '?')} Dateien geändert")
        parts.append(f"  +{overview.get('insertions', 0)} -{overview.get('deletions', 0)} Zeilen")
    funcs = result.get("sections", {}).get("changed_functions", [])
    if funcs:
        parts.append(f"  {len(funcs)} Funktionen geändert")
    result["summary"] = "\n".join(parts)

    # R16-05: zwei Sektionen, beide bisher ohne Fehlermeldung. Die Sektion
    # "diff_overview" schreibt zwei Schluessel (overview + changed_functions) —
    # gezaehlt wird die Sektion, nicht die Schluesselzahl.
    groups = {
        "diff_overview": (result["sections"].get("diff_overview")
                          or result["sections"].get("changed_functions")
                          or {"status": "error"}),
        "uncommitted": (result["sections"].get("uncommitted")
                        or {"status": "error"}),
    }
    degraded = _degradation(result, groups, 2, "analysis_diff_analysis")
    if degraded:
        return degraded
    return fmt_ok(result)
