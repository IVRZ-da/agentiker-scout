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
#: R18-A3: derselbe Beifang als ``*_count``-Feld (``recommendations_count``).
#: R19-A3: ``count``/``total`` sind Gesamtzahlen, kein Fund — sonst meldet
#: ``{"count": 0}`` einen Fund.
_NON_FINDING_BASES = _NON_FINDING_KEYS | {"recommendation", "count", "total"}


def _is_spurious_key(key: str) -> bool:
    """Schluessel, der keinen Fund beschreibt (Beifang/Zaehler/Gesamtzahl)."""
    base = key[:-len("_count")] if key.endswith("_count") else key
    return base in _NON_FINDING_BASES


def _finding_count(findings: dict) -> int:
    """Anzahl der Funde in einem Report-Dict (R15-11).

    R16-19: Listen werden gezaehlt, auch wenn sie leer sind. Vorher fielen leere
    Listen aus der Summe, dann wurden die Schluessel gezaehlt — {critical: [],
    high: []} ergab 2 statt 0, und ein vorhandenes ``items`` verdraengte die
    Kategorien voellig ({items: [1], critical: [1,2,3,4]} -> 1 statt 5).
    R17-01: nur Fund-Listen zaehlen; ``recommendations``/``sources`` sind
    Beifang und blaehen die Zahl auf.
    R18-A2/A3: ``*_count``-Felder gelten auch ohne begleitende Liste, und
    Beifang-Counts (``recommendations_count``) zaehlen nicht mit.
    R18-A1: ``None``-Werte sind kein Fund (``findings=null`` ergab 1).
    R19-A3: der Rueckfall auf die Schluesselzaehlung benutzt dieselbe
    Beifang-Definition — vorher meldete ``{"notes_count": 3}`` einen Fund.
    """
    lists = {k: v for k, v in findings.items()
             if isinstance(v, list) and k not in _NON_FINDING_KEYS}
    counts = [v for k, v in findings.items()
              if k.endswith("_count") and isinstance(v, int)
              and k[:-len("_count")] not in _NON_FINDING_BASES]
    if lists:
        total = sum(len(v) for v in lists.values())
        if total == 0:
            # R16-19: ein explizites Zaehlfeld neben leeren Listen
            # ({hot_path_count: 2, hotspots: []}) nennt die Fundzahl selbst.
            total = sum(counts)
        return total
    if counts:
        # R18-A2: derselbe Inhalt ohne die leere Liste zaehlt jetzt gleich.
        return sum(counts)
    if any(isinstance(v, list) for v in findings.values()):
        # Nur Beifang-Listen (recommendations/sources) — keine Funde (R17-01).
        return 0
    # R19-A3: derselbe Beifang-Filter wie oben. {notes_count: 3} meldete hier
    # einen Fund, weil counts leer blieb und jeder Nicht-None-Wert zaehlte.
    return sum(1 for k, v in findings.items()
               if v is not None and not _is_spurious_key(k))


def analysis_report_tool(args: dict, **kwargs) -> str:
    """Generiert einen strukturierten Analyse-Report und persistiert im fts5-memory."""
    scope = args.get("scope", "")
    findings = args.get("findings", {})
    # R14-31: das Schema erlaubt jetzt Liste und Objekt. Der Handler rechnete
    # nur mit dict — eine Liste scheiterte am Dispatcher-Typfehler, ein String
    # haette len() auf Zeichen gezaehlt.
    if isinstance(findings, list):
        findings = {"items": findings}
    elif findings is None:
        # R18-A1: ein explizites null heisst "keine Funde" — vorher wurde es
        # zu {"value": None} und damit als ein Fund gezaehlt.
        findings = {}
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
