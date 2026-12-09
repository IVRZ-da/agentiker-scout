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


#: Schluessel, die Listen sind, aber keine Funde — R17-01: der R16-19-Fix
#: summierte JEDE Liste, damit zaehlten recommendations/sources als Funde
#: ({items: [1,2], recommendations: [a,b,c]} ergab 5 statt 2).
_NON_FINDING_KEYS = frozenset({
    "recommendations", "sources", "next_steps", "warnings", "errors",
    "notes", "tags", "instructions", "hints",
})


def _finding_count(findings: dict) -> int:
    """Anzahl der Funde in einem Report-Dict (R15-11).

    R16-19: Listen werden gezaehlt, auch wenn sie leer sind. Vorher fielen leere
    Listen aus der Summe, dann wurden die Schluessel gezaehlt — {critical: [],
    high: []} ergab 2 statt 0, und ein vorhandenes ``items`` verdraengte die
    Kategorien voellig ({items: [1], critical: [1,2,3,4]} -> 1 statt 5).
    R17-01: nur Fund-Listen zaehlen; ``recommendations``/``sources`` sind
    Beifang und blaehen die Zahl auf.
    """
    lists = {k: v for k, v in findings.items()
             if isinstance(v, list) and k not in _NON_FINDING_KEYS}
    if lists:
        total = sum(len(v) for v in lists.values())
        if total == 0:
            # R16-19: ein explizites Zaehlfeld neben leeren Listen
            # ({hot_path_count: 2, hotspots: []}) nennt die Fundzahl selbst.
            total = sum(int(v) for k, v in findings.items()
                        if k.endswith("_count") and isinstance(v, int))
        return total
    if any(isinstance(v, list) for v in findings.values()):
        # Nur Beifang-Listen (recommendations/sources) — keine Funde (R17-01).
        return 0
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
            # und schrieb eine leere summary plus leeren path.
            # R16-24: ohne scope stand trotzdem ein leerer ``path=`` in der
            # Historie. Der Schluessel faellt jetzt weg, statt leer zu bleiben.
            meta = {
                "finding_count": report["summary"]["finding_count"],
                "recommendation_count": report["summary"]["recommendation_count"],
            }
            if scope:
                meta["path"] = scope
            _persist_analysis("report", report, meta)
        except Exception as e:
            logger.info("analysis persist skipped — Memory-Backend nicht verfuegbar: %s", e)

    return fmt_ok(report)
