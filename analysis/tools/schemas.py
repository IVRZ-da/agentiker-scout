"""tools/schemas.py — Tool-Schemas geladen aus schemas_data.json.

Alle OpenAPI-ähnlichen Schemas für analysis_* Tools.
Die Daten wurden aus dieser Datei nach schemas_data.json extrahiert
(früher ~770 Zeilen, jetzt ~15 Zeilen + 25 KB JSON).
"""

import json
import logging
from pathlib import Path
from typing import Any

from .intents import TREND_INTENTS

logger = logging.getLogger("scout.schemas")

_SCHEMAS: dict[str, Any] = {}
_json_path = Path(__file__).resolve().parent / "schemas_data.json"
if _json_path.exists():
    try:
        _SCHEMAS = json.loads(_json_path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning("schemas_data.json konnte nicht geladen werden: %s", e)

# R9-05: Das Enum des Trend-Filters kommt aus dem Code, nicht aus der JSON.
# Die JSON bewarb vier Intents, der Handler schrieb zehn (db/performance/
# security/bug/web entstanden in analysis_core) — der Dispatcher wies die
# selbst erzeugten Werte ab. Mit dieser Zuweisung kann das Schema nicht mehr
# hinter dem Code zurueckbleiben.
try:
    _SCHEMAS["ANALYSIS_TREND_SCHEMA"]["parameters"]["properties"]["intent"]["enum"] = list(
        TREND_INTENTS
    )
except (KeyError, TypeError):  # pragma: no cover - nur bei kaputter JSON
    logger.warning("ANALYSIS_TREND_SCHEMA fehlt — Enum bleibt aus der JSON")

# R9-07: Reports duerfen als dict *oder* als JSON-String kommen. Der Handler
# parst Strings seit R8-D-12; die Typ-Pruefung des Dispatchers wies sie vorher
# ab, bevor der Fix greifen konnte.
for _schema_key, _param in (
    ("ANALYSIS_DIFF_SCHEMA", "report_a"),
    ("ANALYSIS_DIFF_SCHEMA", "report_b"),
    ("ANALYSIS_GRAPH_SCHEMA", "report"),
):
    try:
        _SCHEMAS[_schema_key]["parameters"]["properties"][_param]["type"] = ["object", "string"]
    except (KeyError, TypeError):  # pragma: no cover
        logger.warning("%s.%s fehlt — Union-Typ nicht gesetzt", _schema_key, _param)

# R11-03: analysis_security bedient die errors-Sektion ueber search_by_error,
# das einen Fehlertext verlangt. Ohne Schema-Property wies der Dispatcher den
# Parameter als op-fremd ab — die Sektion war damit unerreichbar.
try:
    _SCHEMAS["ANALYSIS_SECURITY_SCHEMA"]["parameters"]["properties"]["error"] = {
        "type": "string",
        "description": "Fehlertext, z.B. 'ImportError'",
    }
except (KeyError, TypeError):  # pragma: no cover
    logger.warning("ANALYSIS_SECURITY_SCHEMA fehlt — error-Parameter nicht ergaenzt")

# ── Module-Level-Re-Export ──────────────────────────────────────
# Alle 25 Schemas werden auf Modulebene bereitgestellt, damit
# 'from .tools.schemas import ANALYSIS_*_SCHEMA' weiterhin funktioniert.

ANALYSIS_INSPECT_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_INSPECT_SCHEMA", {})
ANALYSIS_REPORT_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_REPORT_SCHEMA", {})
ANALYSIS_ARCHITECTURE_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_ARCHITECTURE_SCHEMA", {})
ANALYSIS_DEADCODE_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_DEADCODE_SCHEMA", {})
ANALYSIS_PERFORMANCE_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_PERFORMANCE_SCHEMA", {})
ANALYSIS_SECURITY_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_SECURITY_SCHEMA", {})
ANALYSIS_ASK_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_ASK_SCHEMA", {})
ANALYSIS_DIFF_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_DIFF_SCHEMA", {})
ANALYSIS_TREND_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_TREND_SCHEMA", {})
ANALYSIS_WATCH_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_WATCH_SCHEMA", {})
ANALYSIS_GRAPH_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_GRAPH_SCHEMA", {})
ANALYSIS_PATTERN_DISCOVER_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_PATTERN_DISCOVER_SCHEMA", {})
ANALYSIS_UI_GAP_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_UI_GAP_SCHEMA", {})
ANALYSIS_FRAMEWORK_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_FRAMEWORK_SCHEMA", {})
ANALYSIS_CODE_QUERY_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_CODE_QUERY_SCHEMA", {})
ANALYSIS_CODE_MOVE_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_CODE_MOVE_SCHEMA", {})
ANALYSIS_TIMELINE_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_TIMELINE_SCHEMA", {})
ANALYSIS_DUPLICATES_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_DUPLICATES_SCHEMA", {})
ANALYSIS_DEPENDENCY_RISK_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_DEPENDENCY_RISK_SCHEMA", {})
ANALYSIS_DIFF_ANALYSIS_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_DIFF_ANALYSIS_SCHEMA", {})
ANALYSIS_RISK_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_RISK_SCHEMA", {})
ANALYSIS_REVIEW_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_REVIEW_SCHEMA", {})
ANALYSIS_GRAPH_QUERY_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_GRAPH_QUERY_SCHEMA", {})
ANALYSIS_TEST_INSIGHT_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_TEST_INSIGHT_SCHEMA", {})
ANALYSIS_MIGRATION_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_MIGRATION_SCHEMA", {})
ANALYSIS_UI_INSPECT_SCHEMA: dict = _SCHEMAS.get("ANALYSIS_UI_INSPECT_SCHEMA", {})
