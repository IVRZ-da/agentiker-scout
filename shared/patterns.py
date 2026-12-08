"""Shared Pattern Repository — single source of truth for all 3 domains.

Konsolidiert:
- patterns_core.py aus ~/.hermes/patterns/ (shared_patterns.json)
- bughunt data/patterns/custom_patterns.json (lokal — ENTFÄLLT)
- analysis tools/base.py _run_shared_patterns (Pattern-Ausführung)
"""

from __future__ import annotations

import errno
import fcntl
import json
import logging
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

logger = logging.getLogger("scout.patterns")

# R14-11: Reentranz-Zaehler je Thread + Deadline fuer den Store-Lock.
_lock_state = threading.local()
_STORE_LOCK_TIMEOUT = 10.0

PATTERNS_DIR = Path.home() / ".hermes" / "patterns"
SHARED_PATTERNS_FILE = PATTERNS_DIR / "shared_patterns.json"
PATTERNS_CORE_MIGRATED = PATTERNS_DIR / ".scout_migrated"

# ─── Lazy init ────────────────────────────────────────────────────────────

def _ensure_dirs() -> None:
    PATTERNS_DIR.mkdir(parents=True, exist_ok=True)

class PatternStoreCorrupt(RuntimeError):
    """Pattern-Datei ist kaputt. Wird nie still zu [] (E): sonst wuerde der
    naechste Schreibzyklus den Bestand ueberschreiben."""


def _load_patterns() -> list[dict]:
    """Load all shared patterns from disk.

    Fehlt die Datei, ist der Store leer. Ist sie kaputt, wird
    PatternStoreCorrupt geworfen: Die Datei bleibt dann unangetastet.
    """
    _ensure_dirs()
    if not SHARED_PATTERNS_FILE.exists():
        return []
    try:
        data = json.loads(SHARED_PATTERNS_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise PatternStoreCorrupt(f"{SHARED_PATTERNS_FILE}: {e}") from e
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("patterns"), list):
        return data["patterns"]
    raise PatternStoreCorrupt(f"{SHARED_PATTERNS_FILE}: unerwartete Struktur")

def _write_json_atomic(path: Path, data) -> None:
    """Atomares JSON-Schreiben: Temp-Datei im selben Verzeichnis, fsync, os.replace.

    R13-01: Ein Absturz mitten im Schreiben laesst die Zieldatei unveraendert
    (alter Stand) statt abgeschnitten. Das Temp-File wird bei Fehlern entfernt.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent),
                                    prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            # Aufraeumen nach fehlgeschlagenem Write; der Originalfehler wird weitergereicht.
            pass
        raise


def _save_patterns(patterns: list[dict]) -> None:
    """Save all shared patterns to disk (atomar, R13-01).

    Achtung: Aufrufer muessen _store_lock() bereits halten (RMW-Zyklus).
    """
    _ensure_dirs()
    _write_json_atomic(SHARED_PATTERNS_FILE, patterns)


@contextmanager
def _store_lock() -> Iterator[None]:
    """Exklusiver flock ueber den gesamten Lese-Modify-Schreib-Zyklus (R13-01/B).

    R14-11: zwei Haerten.
    1. Reentranz: ``flock`` haengt an der open file description, nicht am
       Prozess — ein zweiter ``_store_lock`` im selben Thread blockierte
       dauerhaft und legte danach alle Schreiber des Prozesses still.
       Ein threading.local-Zaehler laesst verschachtelte Aufrufe durch.
    2. Timeout: ``LOCK_EX`` blockierte unbegrenzt. ``LOCK_NB`` mit Deadline
       macht aus einem verklemmten Lock einen sichtbaren TimeoutError.
    """
    depth = getattr(_lock_state, "depth", 0)
    if depth:
        _lock_state.depth = depth + 1
        try:
            yield
        finally:
            _lock_state.depth = depth
        return

    _ensure_dirs()
    lock_path = PATTERNS_DIR / ".shared_patterns.lock"
    deadline = time.monotonic() + _STORE_LOCK_TIMEOUT
    with open(lock_path, "a+") as fh:
        while True:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as e:
                if e.errno not in (errno.EACCES, errno.EAGAIN):
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        f"Pattern-Store-Lock nicht erhalten innerhalb "
                        f"{_STORE_LOCK_TIMEOUT}s ({lock_path})"
                    ) from e
                time.sleep(0.05)
        _lock_state.depth = 1
        try:
            yield
        finally:
            _lock_state.depth = 0
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

# ─── Public API ──────────────────────────────────────────────────────────

# Felder, die ein Update aus dem Altbestand uebernimmt (R13/C): Statistik und Herkunft.
_ERHALT_FELDER = ("created_at", "match_count")


def save_pattern(pattern_data: dict) -> str:
    """Save a pattern to the shared repository.

    Args:
        pattern_data: Dict with pattern_id, name, description, scan_pattern, etc.

    Returns:
        Pattern ID (existing or newly generated).
    """
    with _store_lock():
        patterns = _load_patterns()
        pid = pattern_data.get("pattern_id", "")

        if pid:
            # Update existing: Erhalt-Felder aus dem Altbestand (R13/C), uebrige aus dem neuen Dict
            for i, p in enumerate(patterns):
                if p.get("pattern_id") == pid:
                    merged = dict(pattern_data)
                    for keep in _ERHALT_FELDER:
                        if keep in p:
                            merged[keep] = p[keep]
                    patterns[i] = merged
                    break
            else:
                patterns.append(pattern_data)
        else:
            # Generate new ID (P001, P002, ...)
            existing_ids = {p.get("pattern_id", "") for p in patterns}
            counter = 1
            while f"P{counter:03d}" in existing_ids:
                counter += 1
            pid = f"P{counter:03d}"
            pattern_data["pattern_id"] = pid
            pattern_data["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            patterns.append(pattern_data)

        _save_patterns(patterns)
    logger.debug("scout.patterns: Pattern %s gespeichert", pid)
    return pid



def get_pattern(pattern_id: str) -> Optional[dict]:
    """Get a single pattern by ID."""
    patterns = _load_patterns()
    for p in patterns:
        if p.get("pattern_id") == pattern_id:
            return p
    return None


def get_patterns_for_analysis(scan_language: str = "") -> list[dict]:
    """Get all patterns applicable for analysis (security, deadcode scans).

    Args:
        scan_language: Optional language filter (python, typescript, go).

    Returns:
        List of pattern dicts with scan_pattern, category, language, etc.
    """
    scan_language = str(scan_language or "").strip().lower()
    patterns = _load_patterns()
    if not scan_language:
        return patterns

    lang_map = {
        "python": {"py"},
        # R4-20: JavaScript ist eine eigene Sprache, kein TS-Anhaengsel.
        # R11-06: der Shared-Store enthaelt ausschliesslich
        # ``**/*.{ts,tsx}``-Globs; mit nur {js,jsx,mjs,cjs} lieferte
        # ``javascript`` auf jedem Host 0 Patterns. JS/TS teilen die
        # Web-Sprachfamilie, deshalb erbt javascript die ts/tsx-Globs.
        "javascript": {"js", "jsx", "mjs", "cjs", "ts", "tsx"},
        "typescript": {"ts", "tsx", "js", "jsx"},
        "go": {"go"},
        "rust": {"rs"},
    }
    valid_exts = lang_map.get(scan_language, set())
    if not valid_exts:
        # R11-08: Frueher lief ein nicht normalisierter Wert still durch und
        # ergab 0 Patterns ('python ' mit Leerzeichen, 'PHP' gross). Normalisiert
        # wird oben; bleibt die Sprache unbekannt, ist das Ergebnis weiter leer,
        # aber die Ursache ist jetzt benannt.
        logger.info("get_patterns_for_analysis: unbekannte Sprache %r", scan_language)
        return [p for p in patterns
                if str(p.get("scan_language") or "").strip().lower() == scan_language]

    return [
        p for p in patterns
        if str(p.get("scan_language") or "").strip().lower() == scan_language
        or _glob_matches_language(p.get("scan_file_glob", ""), valid_exts)
    ]


def get_patterns_for_frameworks(
    frameworks: dict,
    scan_language: str = "",
) -> list[dict]:
    """Get patterns applicable for specific frameworks.

    Filters shared patterns based on detected frameworks.
    Patterns without framework metadata are treated as generic ("*").

    Args:
        frameworks: Framework dict from FrameworkDetector.detect().frameworks
                    e.g. { "backend": [{"name": "medusa-v2"}, ...] }
        scan_language: Optional additional language filter.

    Returns:
        Filtered list of pattern dicts.
    """
    patterns = get_patterns_for_analysis(scan_language)
    if not patterns:
        return []

    # Extrahiere Framework-Namen aus dem Profil
    detected_names: set[str] = {"*"}  # "*" = generische Patterns immer laden
    for fw_list in frameworks.values():
        if isinstance(fw_list, dict):
            fw_list = [fw_list]
        if not isinstance(fw_list, (list, tuple, set)):
            continue
        for fw in fw_list:
            if isinstance(fw, dict):
                name = fw.get("name", "")
            elif isinstance(fw, str):
                # R11-07: eine reine Namensliste ({"backend": ["django"]}) ist
                # gueltig — vorher fiel sie auf getattr("django", "name") = ""
                # zurueck und filterte alles weg.
                name = fw
            else:
                name = getattr(fw, "name", "")
            # R11-07: ein leerer Name ist kein Framework — er matchte sonst
            # Patterns, deren frameworks-Liste "" enthaelt, und die Antwort
            # sah gefiltert aus, obwohl sie es nicht war.
            name = str(name or "").strip().lower()
            if name:
                detected_names.add(name)

    filtered: list[dict] = []
    for p in patterns:
        p_frameworks = p.get("frameworks") or ["*"]
        if isinstance(p_frameworks, str):
            p_frameworks = [p_frameworks]
        p_frameworks = [str(fw).strip().lower() for fw in p_frameworks if str(fw).strip()]
        # Pattern gilt wenn: kein Framework-Eintrag oder "*" (generisch) ODER
        # eins der Pattern-Frameworks im detected Namespace.
        if not p_frameworks or "*" in p_frameworks or any(
                fw in detected_names for fw in p_frameworks):
            filtered.append(p)

    return filtered


def _glob_matches_language(glob: str, valid_exts: set[str]) -> bool:
    """Check if a file glob matches a language's extensions."""
    import fnmatch
    for ext in valid_exts:
        if fnmatch.fnmatch(glob, f"*{ext}") or fnmatch.fnmatch(glob, f"*.{ext}"):
            return True
        if ext in glob:  # fallback for list globs like **/*.{ts,tsx}
            return True
    return False


def increment_match_count(pattern_id: str) -> None:
    """Increment match count for a pattern (tracking stats)."""
    increment_match_counts({pattern_id: 1})


def increment_match_counts(counts: dict[str, int]) -> None:
    """Gebündelte Zaehler: ein Lock, ein Load, ein Write (R14-02).

    Vorher schrieb jeder Treffer den kompletten Store neu (3 MB + fsync,
    131 ms je Aufruf bei 3922 Patterns) — ein Scan ueber zwei Dateien
    verbrachte 97 % seiner Laufzeit damit. Jetzt kommt ein Dict herein und
    der Store wird genau einmal angefasst.
    """
    if not counts:
        return
    with _store_lock():
        patterns = _load_patterns()
        by_id = {p.get("pattern_id"): p for p in patterns}
        changed = False
        for pid, step in counts.items():
            pattern = by_id.get(pid)
            if pattern is None:
                continue
            pattern["match_count"] = pattern.get("match_count", 0) + int(step)
            changed = True
        if changed:
            _save_patterns(patterns)

def count_patterns() -> int:
    """Count total patterns in repository."""
    return len(_load_patterns())


def list_all_patterns() -> list[dict]:
    """List all patterns with metadata."""
    return _load_patterns()


def get_patterns_by_category(category: str) -> list[dict]:
    """Get patterns filtered by category."""
    return [p for p in _load_patterns() if p.get("category") == category]


def delete_pattern(pattern_id: str) -> bool:
    """Delete a pattern by ID."""
    with _store_lock():
        patterns = _load_patterns()
        before = len(patterns)
        patterns = [p for p in patterns if p.get("pattern_id") != pattern_id]
        if len(patterns) < before:
            _save_patterns(patterns)
            return True
        return False



def migrate_bughunt_custom_patterns() -> int:
    """Migrate custom patterns from bughunt's local store into shared repository.

    Called once during scout activation. F: Lesen, Mergen und Schreiben laufen
    unter einem Lock in einer einzigen Schreibung. Der Marker wird erst NACH dem
    erfolgreichen Schreiben gesetzt (atomar), damit ein Abbruch einen Neulauf
    erlaubt statt die Migration als erledigt zu markieren.
    """
    bughunt_custom = (
        Path.home() / ".hermes" / "plugins" / "bughunt" / "data" / "patterns" / "custom_patterns.json"
    )
    if not bughunt_custom.exists():
        return 0

    if PATTERNS_CORE_MIGRATED.exists():
        return 0

    try:
        custom_data = json.loads(bughunt_custom.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        logger.warning("scout.patterns: Migration uebersprungen, Quelle unlesbar: %s", e)
        return 0
    if not isinstance(custom_data, list):
        custom_data = custom_data.get("patterns", []) if isinstance(custom_data, dict) else []

    try:
        with _store_lock():
            patterns = _load_patterns()
            existing_ids = {p.get("pattern_id") for p in patterns}
            migrated = 0
            for pat in custom_data:
                pid = pat.get("pattern_id")
                if pid and pid not in existing_ids:
                    patterns.append(pat)
                    existing_ids.add(pid)
                    migrated += 1
            # Eine einzige Schreibung des Stores ...
            _save_patterns(patterns)
            # ... dann erst der Marker (atomar), damit ein Abbruch vorher einen Neulauf erlaubt.
            _write_json_atomic(
                PATTERNS_CORE_MIGRATED,
                {"migrated": migrated, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
            )
        logger.info("scout.patterns: %d custom patterns migriert", migrated)
        return migrated
    except PatternStoreCorrupt as e:
        logger.warning("scout.patterns: Migration abgebrochen, Store unlesbar: %s", e)
        return 0
    except Exception as e:
        logger.warning("scout.patterns: Migration fehlgeschlagen: %s", e)
        return 0
