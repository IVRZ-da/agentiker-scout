"""Bug-Hunt Datenmodell — Finding und BugHuntSession.

Finding: Ein einzelnes Bug-Finding (title, severity, file, line, ...)
BugHuntSession: Ein Scan-Durchlauf (findings, status, project)
"""

import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ======================================================================
# Pfade — eine Wahrheit in shared/paths.py (Nutzdaten ausserhalb des Repos)
# ======================================================================

PLUGIN_DIR = Path(__file__).parent.parent

from scout.shared import paths as _paths  # noqa: E402

DATA_DIR = _paths.DATA_ROOT
SESSIONS_DIR = _paths.SESSIONS_DIR
PATTERNS_DIR = _paths.PATTERNS_DIR
CUSTOM_PATTERNS_FILE = _paths.CUSTOM_PATTERNS_FILE
CUSTOM_PREFIX = "CUSTOM_"
MAX_CUSTOM_PATTERNS = 500
MAX_SESSIONS = 100
SESSION_TTL_DAYS = 30

# ======================================================================
# Konstanten
# ======================================================================

SEVERITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "INFO": 4}
SEVERITY_VALUES = list(SEVERITY_ORDER.keys())

FINDING_STATUSES = [
    "open", "triaged", "in_progress", "fixed",
    "verified", "false_positive", "wont_fix",
]

#: Status, die einen Befund als abgeschlossen markieren (R4-12). Sie zaehlen
#: weder im Report noch in stats/close als offene Funde.
CLOSED_FINDING_STATUSES = frozenset({"fixed", "verified", "false_positive", "wont_fix"})

FINDING_CATEGORIES = [
    "security", "code-quality", "typescript", "react-next",
    "admin-ui", "performance", "testing", "dependency",
    "database", "other",
]


def _title_key(title: str) -> str:
    """Titel als Vergleichsschluessel: Whitespace/Case egal."""
    return " ".join(str(title or "").split()).casefold()


# ======================================================================
# Datenmodell: Finding
# ======================================================================

class Finding:
    """Ein einzelnes Bug-Finding."""

    def __init__(self, title: str = "", severity: str = "P2",
                 category: str = "other", file: str = "", line: int = 0,
                 description: str = "", evidence: str = "",
                 pattern_id: str = "", suggested_fix: str = "",
                 status: str = "open", column: int = 0):
        self.id = str(uuid.uuid4())[:8]
        self.title = title
        self.severity = severity
        self.category = category
        self.file = file
        self.line = line
        # R4-22: die Spalte gehoert zur Fundstelle. Ohne sie kollabieren zwei
        # Treffer desselben Musters auf einer Zeile im Dedupe-Schluessel.
        self.column = column
        self.description = description
        self.evidence = evidence
        self.pattern_id = pattern_id
        self.suggested_fix = suggested_fix
        self.status = status
        self.notes = ""
        now = datetime.now(timezone.utc).isoformat()
        self.created_at = now
        self.updated_at = now

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, d: dict) -> "Finding":
        f = cls()
        for k, v in d.items():
            setattr(f, k, v)
        return f

    @staticmethod
    def validate_severity(v: str) -> bool:
        return v.upper() in SEVERITY_VALUES

    @staticmethod
    def validate_status(v: str) -> bool:
        return v in FINDING_STATUSES


# ======================================================================
# Datenmodell: BugHuntSession
# ======================================================================

class BugHuntSession:
    """Eine Bug-Hunt Session (entspricht einem Scan-Durchlauf)."""

    def __init__(self, project: str = "", scope: str = "quick",
                 focus_areas: Optional[list[str]] = None):
        self.session_id = str(uuid.uuid4())[:12]
        self.project = project
        self.scope = scope  # quick, comprehensive, custom
        self.focus_areas = focus_areas or []
        self.findings: list[dict] = []
        self.status = "open"
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.closed_at: Optional[str] = None
        self.summary = ""
        self.scan_count = 0

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, d: dict) -> "BugHuntSession":
        s = cls()
        for k, v in d.items():
            setattr(s, k, v)
        return s

    def add_finding_unique(self, finding: Finding) -> tuple[str, bool]:
        """Finding hinzufügen; gibt ``(finding_id, created)`` zurück.

        Duplikat = gleicher file + line + pattern_id **und gleicher Titel** und
        Status nicht abgeschlossen. Der Titel gehörte vorher nicht zum
        Schlüssel: zwei verschiedene Befunde an derselben Datei/Zeile (etwa
        "Enum-Union fehlt" und "Sammelbefund P2") galten als derselbe Eintrag,
        der zweite verschwand still und der Aufrufer bekam die id des ersten
        zurueck (Befund 66223f0b).

        ``created=False`` sagt dem Aufrufer, dass nichts gespeichert wurde.
        """
        key = _title_key(finding.title)
        has_id_fields = bool(finding.file or finding.pattern_id)
        if has_id_fields:
            for existing in self.findings:
                existing_col = int(existing.get("column", 0) or 0)
                new_col = int(finding.column or 0)
                if (existing.get("file") == finding.file
                        and existing.get("line") == finding.line
                        # R4-22: gleiche Zeile, andere Spalte = anderer Fund.
                        # Spalte 0 heisst "unbekannt" (Alt-Findings aus der Zeit
                        # vor dem Feld, grep-Treffer ohne Position): sie ist
                        # Wildcard, sonst legt der erste Re-Scan nach dem
                        # Upgrade fuer jeden Altbefund ein Duplikat an.
                        and (existing_col == new_col or existing_col == 0 or new_col == 0)
                        and existing.get("pattern_id") == finding.pattern_id
                        and _title_key(existing.get("title", "")) == key
                        and existing.get("status") not in
                        ("fixed", "verified", "false_positive")):
                    return existing["id"], False
        d = finding.to_dict()
        # Letzte Sicherung: eine zufaellig doppelte uuid8 darf keinen fremden
        # Eintrag ueberschreiben oder den neuen verschlucken.
        taken = {f.get("id") for f in self.findings}
        while d["id"] in taken:
            d["id"] = str(uuid.uuid4())[:8]
        self.findings.append(d)
        return d["id"], True

    def add_finding(self, finding: Finding) -> str:
        """Finding hinzufügen (mit Duplikat-Prüfung). Gibt die finding_id zurück."""
        return self.add_finding_unique(finding)[0]

    def update_finding(self, finding_id: str, updates: dict) -> bool:
        """Finding aktualisieren. Returns True bei Erfolg."""
        for existing in self.findings:
            if existing["id"] == finding_id:
                allowed = {"severity", "status", "notes", "suggested_fix", "title", "description"}
                for k, v in updates.items():
                    if k in allowed:
                        existing[k] = v
                existing["updated_at"] = datetime.now(timezone.utc).isoformat()
                return True
        return False

    def get_findings(self, severity: str = None, status: str = None,
                     category: str = None, file: str = None) -> list[dict]:
        """Gefilterte Findings, sortiert nach Severity (P0 zuerst)."""
        results = self.findings
        if severity:
            results = [f for f in results if f.get("severity", "").upper() == severity.upper()]
        if status:
            results = [f for f in results if f.get("status") == status]
        if category:
            results = [f for f in results if f.get("category") == category]
        if file:
            results = [f for f in results if file.lower() in f.get("file", "").lower()]
        return sorted(results, key=lambda x: SEVERITY_ORDER.get(x.get("severity", "P3"), 5))

    def findings_count(self, only_open: bool = False) -> dict[str, int]:
        """Zählung pro Severity.

        ``only_open=True`` laesst abgeschlossene Findings weg (``fixed``,
        ``verified``, ``false_positive``, ``wont_fix``). R4-12: Report, stats und
        close zaehlten vorher ``false_positive`` als offene P0 mit — nach einer
        Triage standen 60 Fixture-Treffer weiter im Ergebnisdokument.
        """
        counts = {s: 0 for s in SEVERITY_VALUES}
        for f in self.findings:
            if only_open and f.get("status") in CLOSED_FINDING_STATUSES:
                continue
            sev = f.get("severity", "P3")
            if sev in counts:
                counts[sev] += 1
        return counts

    def close(self, summary: str = "") -> None:
        """Session als abgeschlossen markieren."""
        self.status = "closed"
        self.closed_at = datetime.now(timezone.utc).isoformat()
        self.summary = summary
