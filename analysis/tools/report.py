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
    recommendations = args.get("recommendations", [])
    persist = args.get("persist", True)

    report = {
        "tool": "analysis_report",
        "scope": scope,
        "findings": findings,
        "recommendations": recommendations,
        "timestamp": datetime.now().isoformat(),
        "summary": {
            # R14-31: bei einer Liste zaehlt die Anzahl der Eintraege, nicht die
            # Laenge des Normalisierungs-Dicts (das war immer 1).
            "finding_count": (
                len(findings["items"])
                if isinstance(findings.get("items"), list)
                else len(findings)
            ),
            "recommendation_count": len(recommendations),
        },
    }

    if persist:
        try:
            _persist_analysis("report", report, {
                "scope": scope,
                "findings": findings,
                "recommendations": recommendations,
            })
        except Exception as e:
            logger.info("analysis persist skipped — Memory-Backend nicht verfuegbar: %s", e)

    return fmt_ok(report)
