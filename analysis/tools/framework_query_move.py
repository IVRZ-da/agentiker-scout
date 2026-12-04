"""framework_query_move.py — analysis_framework/query/move Tool-Handler.

Extracted from analysis_tools.py (Phase C) for modularity.
Enthält Framework-Detection, Code-Query und Code-Move Tools.
"""

from __future__ import annotations

from scout._fmt import fmt_err, fmt_ok

# ---------------------------------------------------------------------------
# analysis_framework Tool
# ---------------------------------------------------------------------------


def _cap_evidence(profile: dict, limit: int = 10) -> None:
    """Kuerzt Evidenz-Listen auf ``limit`` Eintraege und behaelt den Zaehler.

    R11/S3-05: ``profile.to_dict()`` lieferte fuer ein einziges Framework 275
    Datei-Eintraege (31.810 Zeichen). Die Aussage ("python, medium") aendert
    sich durch Beispiele nicht, die Groesse schon.
    """
    frameworks = profile.get("frameworks") if isinstance(profile, dict) else None
    if not isinstance(frameworks, dict):
        return
    for entries in frameworks.values():
        if not isinstance(entries, list):
            continue
        for fw in entries:
            if not isinstance(fw, dict):
                continue
            evidence = fw.get("evidence")
            if isinstance(evidence, list) and len(evidence) > limit:
                fw["evidence_total"] = len(evidence)
                fw["evidence"] = evidence[:limit]


def analysis_framework_tool(args: dict, **kwargs) -> str:
    """Handler für analysis_framework — Framework-Profil anzeigen."""

    path = str(args.get("path") or "").strip()
    if not path:
        return fmt_err("path ist erforderlich")

    fast = args.get("fast", False)

    try:
        from scout.shared.framework_detector import (
            FrameworkDetector,
            format_profile_summary,
        )
        detector = FrameworkDetector(path)
        profile = detector.detect_fast() if fast else detector.detect()
        profile_dict = profile.to_dict()
        # R11/S3-05: ein einzelnes Framework-Profil trug 275 Evidenz-Eintraege
        # (31.810 Zeichen). Fuer "erkannt: python (medium)" reichen Beispiele;
        # der Gesamtzaehler bleibt erhalten.
        _cap_evidence(profile_dict)
        summary = format_profile_summary(profile_dict)

        return fmt_ok({
            "path": path,
            "profile": profile_dict,
            "summary": summary,
            # Kein ``instruction`` mehr: es wiederholte die summary noch einmal
            # (13,7 KB Doppelung pro Aufruf, R11/S3-05).
        })
    except ValueError as e:
        return fmt_err(str(e))
    except Exception as e:
        return fmt_err(f"Framework-Analyse fehlgeschlagen: {e}")


# ---------------------------------------------------------------------------
# analysis_code_query Tool
# ---------------------------------------------------------------------------
