"""analysis_review Tool — Automated Code Review.

Composite aus code_review_assistant + code_security_scan + code_diff_analysis.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from scout._fmt import fmt_err, fmt_ok

from .base import _count_completed, _parallel_dispatch, _validate_and_resolve_path

logger = logging.getLogger("analysis")


def analysis_review_tool(args: dict, **kwargs) -> str:
    """Vollständiger Code-Review zwischen zwei Git-Refs."""
    path = args.get("path", "")
    base = args.get("base", "main")
    head = args.get("head", "HEAD")
    max_files = min(args.get("max_files", 10), 30)
    include_security = args.get("include_security", True)

    path_error, resolved_path = _validate_and_resolve_path(path, require_exists=True)
    if path_error:
        return fmt_err(f"{path_error} (path: {path})")
    path = resolved_path

    result: dict[str, Any] = {
        "path": path,
        "base": base,
        "head": head,
        "sections": {},
    }

    # Parallel: code_review_assistant + code_diff_analysis
    review_calls = [
        {"key": "review_assistant", "name": "code_review_assistant",
         "kwargs": {"path": path, "base": base, "head": head, "max_files": max_files}},
        {"key": "diff_analysis", "name": "code_diff_analysis",
         "kwargs": {"path": path, "base": base, "head": head, "max_files": max_files}},
    ]
    if include_security:
        review_calls.append({
            "key": "security_scan", "name": "code_security_scan",
            "kwargs": {"path": path, "severity": "all"},
        })

    ctx = _parallel_dispatch(review_calls)
    # R15-03: Totalausfall erkennen. Ohne die Zaehlung war ein reiner
    # *_error-Kontext nicht von echten Null-Sektionen zu unterscheiden, und
    # das Tool meldete "0 Dateien | +0 -0, Security: 0 Findings" als Erfolg.
    # R16-04: die Zaehlung allein reichte nicht — eine EINZELNE ausgefallene
    # Sektion wurde als {0,0,0} bzw. "{}" erfunden, und degraded blieb False,
    # solange irgendeine andere Sektion antwortete.
    requested = len(review_calls)
    completed = _count_completed(ctx)
    result["sections_requested"] = requested
    result["sections_completed"] = completed
    result["degraded"] = completed < requested

    # Nur relevante Metriken extrahieren — und nur aus Sektionen, die
    # tatsaechlich geantwortet haben. Ein fehlendes Ergebnis ist kein Nullwert.
    if "diff_analysis_error" not in ctx:
        diff_data = ctx.get("diff_analysis")
        if isinstance(diff_data, dict) and diff_data:
            result["sections"]["diff_overview"] = {
                "changed_files": diff_data.get("changed_files",
                               diff_data.get("summary", {}).get("changed_files", 0)),
                "insertions": diff_data.get("insertions",
                              diff_data.get("summary", {}).get("insertions", 0)),
                "deletions": diff_data.get("deletions",
                             diff_data.get("summary", {}).get("deletions", 0)),
            }

    # R15-09: ohne include_security wurde die Sektion nie angefordert — eine
    # Aussage "Security: 0 Findings" ist dann erfunden. Leere Trefferlisten
    # zaehlen ebenfalls nicht als Befund.
    sec_data = ctx.get("security_scan", {}) if include_security else {}
    if isinstance(sec_data, dict) and sec_data and "security_scan_error" not in ctx:
        findings = sec_data.get("findings", [])
        result["sections"]["security"] = {
            "total_findings": len(findings) if isinstance(findings, list) else 0,
        }

    if "review_assistant_error" not in ctx:
        review_data = ctx.get("review_assistant")
        if isinstance(review_data, dict) and review_data:
            result["sections"]["review_summary"] = review_data.get(
                "summary", str(review_data)[:500])

    parts = [f"🔍 Code-Review: {base} → {head}"]
    overview = result.get("sections", {}).get("diff_overview", {})
    if overview:
        parts.append(f"  {overview.get('changed_files', '?')} Dateien | "
                     f"+{overview.get('insertions', 0)} -{overview.get('deletions', 0)}")
    sec = result.get("sections", {}).get("security", {})
    if sec:
        parts.append(f"  Security: {sec.get('total_findings', 0)} Findings")
    if completed < requested:
        parts.append(f"  ⚠️ {requested - completed} von {requested} Sektionen ausgefallen")
    result["summary"] = "\n".join(parts)

    # R15-03: kein "ok" fuer einen Lauf, in dem keine Sektion geantwortet hat.
    if completed == 0:
        data = json.loads(fmt_ok(result))
        data["status"] = "error"
        data["ok"] = False
        data["degraded"] = True
        data["message"] = (
            "analysis_review: keine Sektion lieferbar (code_intel nicht verfuegbar?)"
        )
        return json.dumps(data, ensure_ascii=False)

    # R16-04: ein Teilausfall ist sichtbar, kein sauberes "ok".
    if completed < requested:
        data = json.loads(fmt_ok(result))
        data["status"] = "partial"
        data["message"] = (
            f"analysis_review: {requested - completed} von {requested} Sektionen "
            "ausgefallen — Ergebnis unvollstaendig"
        )
        return json.dumps(data, ensure_ascii=False)

    return fmt_ok(result)
