"""
research_core.py — Research Session-Tracker für fts5-memory-Integration.

Stellt get_active_research() bereit, das von shared/memory.py
für die Post-Session-Persistenz verwendet wird.
"""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PLUGIN_DIR = Path(__file__).parent

# A2: Der Tracker wird von research_hooks nach SCOUT_DATA_DIR/research/ geschrieben
# (_paths.RESEARCH_TRACKER_FILE). Vorher zeigte dieser Pfad ins Plugin-Verzeichnis —
# die gelesene Datei existierte produktiv nie, die Domain schrieb deshalb nichts.
try:
    from scout.shared.paths import PLANS_DIR as _PLANS_DIR
    from scout.shared.paths import RESEARCH_TRACKER_FILE as TRACKER_PATH
except ImportError:  # pragma: no cover - Fallback ohne shared.paths
    TRACKER_PATH = PLUGIN_DIR / "data" / "_tracker.json"
    _PLANS_DIR = PLUGIN_DIR / "data" / "plans"


def _query_for(research_id: str) -> str:
    """Die Query steht im Plan, nicht im Tracker (der hat nur firecrawl_calls)."""
    try:
        plan_file = _PLANS_DIR / f"{research_id}.json"
        if plan_file.is_file():
            plan = json.loads(plan_file.read_text())
            return str(plan.get("query") or plan.get("original_query") or "")
    except Exception as exc:  # noqa: BLE001
        logger.debug("research_core: Plan %s nicht lesbar: %s", research_id, exc)
    return ""


def get_active_research() -> dict | None:
    """Get current active research session from tracker.

    Returns:
        Dict with query, sources_count if a research is active, else None.
    """
    try:
        if TRACKER_PATH.exists():
            data = json.loads(TRACKER_PATH.read_text())
            research_id = data.get("research_started")
            if research_id:
                return {
                    "query": data.get("query") or _query_for(str(research_id)),
                    "sources_count": len(data.get("firecrawl_calls", [])),
                    "research_id": research_id,
                    # Der Tracker weiss, ob research_save schon lief — sonst
                    # landet ein halbfertiger Stand als "deep_research" in der DB.
                    "status": "complete" if data.get("research_saved") else "partial",
                }
    except Exception as e:
        logger.debug("research_core: failed to load tracker: %s", e)
    return None
