"""Report-Tool für strukturierte Analyse-Reports.

Extrahiert aus analysis_tools.py:
  - analysis_report_tool: Report-Generierung + fts5-memory-Persistenz
"""

from __future__ import annotations

import logging
from datetime import datetime

from scout._fmt import fmt_ok

from .base import _persist_analysis

logger = logging.getLogger("analysis")


def _finding_count(findings: dict) -> int:
    """Anzahl der Funde in einem Report-Dict (R15-11)."""
    items = findings.get("items")
    if isinstance(items, list):
        return len(items)
    lists = [v for v in findings.values() if isinstance(v, list) and v]
    if lists:
        return sum(len(v) for v in lists)
    return len(findings)


def analysis_report_tool(args: dict, **kwargs) -> str:
    """Generiert einen strukturierten Analyse-Report und persistiert im fts5-memory."""
    scope = args.get("scope", "")
    findings = args.get("findings", {})
    # R14-31: das Schema erlaubt jetzt Liste und Objekt. Der Handler rechnete
    # nur mit dict — eine Liste scheiterte am Dispatcher-Typfehler, ein String
    # haette len() auf Zeichen gezaehlt.
    if isinstance(findings, list):
        findings = {"items": findings}
    elif not isinstance(findings, dict):
        findings = {"value": findings}
    # R15-10: recommendations genauso normalisieren wie findings — ein String
    # wurde vorher zeichenweise gezaehlt (len("kein Array") == 10).
    recommendations = args.get("recommendations", [])
    if isinstance(recommendations, str):
        recommendations = [recommendations]
    elif not isinstance(recommendations, list):
        recommendations = []
    persist = args.get("persist", True)

    report = {
        "tool": "analysis_report",
        "scope": scope,
        "findings": findings,
        "recommendations": recommendations,
        "timestamp": datetime.now().isoformat(),
        "summary": {
            # R14-31 + R15-11: bei einer Liste zaehlt die Anzahl der Eintraege.
            # Bei einem Objekt ohne "items" summieren wir die Listenwerte —
            # {'critical':[..],'high':[..]} hat drei Funde, nicht zwei Schluessel.
            "finding_count": _finding_count(findings),
            "recommendation_count": len(recommendations),
        },
    }

    if persist:
        try:
            # R15-12: der Persistenz-Aufruf gab nur scope/findings/
            # recommendations weiter — _build_summary_line kennt keines davon
            # und schrieb eine leere summary plus leeren path. analysis_trend
            # konnte daraus nie etwas anzeigen.
            _persist_analysis("report", report, {
                "path": scope,
                "finding_count": report["summary"]["finding_count"],
            })
        except Exception as e:
            logger.info("analysis persist skipped — Memory-Backend nicht verfuegbar: %s", e)

    return fmt_ok(report)
