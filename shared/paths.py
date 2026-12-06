"""shared/paths.py — eine Wahrheit fuer alle Nutzdaten-Pfade des Plugins.

Warum
-----
Nutzdaten (Sessions, Recherche-Ergebnisse, Custom-Patterns) gehoerten bisher
in das Plugin-Verzeichnis (``bughunt/data/``, ``research/data/``). Folgen:

* ein Plugin-Update ueberschreibt oder verwirrt Nutzdaten,
* Backups muessen Code und Daten auseinanderhalten,
* Tests schrieben in die echten Datenverzeichnisse (ueber 1000 Leichen).

Deshalb liegt alles Nutzdaten-Zeug jetzt in ``~/.hermes/data/scout`` — neben den
Daten der anderen Plugins, nicht im Code-Repo.

Ueberschreiben
--------------
``SCOUT_DATA_DIR`` setzen, um ein anderes Wurzelverzeichnis zu nutzen. Tests
und ``scripts/run_evals.py`` tun genau das, damit sie nichts Echtes anfassen.

Versionierte Ausnahme
---------------------
``bughunt/data/patterns_data.json`` (die 69 Built-in-Patterns) ist *Code*, kein
Nutzdatenverzeichnis. Sie bleibt im Plugin und wird hier bewusst nicht angefasst.
"""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

logger = logging.getLogger("scout.paths")

PLUGIN_DIR = Path(__file__).resolve().parent.parent

#: Verzeichnisname unter ``<hermes-home>/plugin-data/``.
PLUGIN_SLUG = "agentiker-scout"

#: Umgebungsvariable, die das Wurzelverzeichnis fuer Nutzdaten ueberschreibt.
ENV_DATA_DIR = "SCOUT_DATA_DIR"


def legacy_root() -> Path:
    """Alter Wurzelpfad (vor der Profil-Trennung) — nur noch fuer die Migration.

    R5-20: Der Pfad war hart auf ``~/.hermes/data/scout`` verdrahtet. Mit
    fremdem ``HERMES_HOME`` migrierte ein Lauf deshalb den Store des
    *Default*-Profils in das fremde Profil — und loeschte die Quelle
    (``shutil.move``). Der Legacy-Pfad gehoert immer zu dem Home, in dem wir
    gerade laufen.
    """
    return _hermes_home() / "data" / "scout"


def _expand(raw: str) -> Path:
    """``Path.expanduser`` ohne Import-Risiko (S3-09).

    ``expanduser`` wirft ``RuntimeError``, wenn der Benutzer nicht existiert
    (``SCOUT_DATA_DIR=~tippfehler``). Der Aufruf stand auf Modulebene — der
    ganze Plugin-Import starb, alle drei Namespaces und jedes Tool verschwanden.
    Im Fehlerfall bleibt der Rohpfad stehen.
    """
    try:
        return Path(raw).expanduser()
    except (RuntimeError, ValueError, OSError):
        return Path(raw)


def _hermes_home() -> Path:
    """Hermes-Home: ``$HERMES_HOME`` vor Host-Modul, sonst ``~/.hermes``.

    Die Env-Variable gewinnt, weil sie auch ohne Host gilt (Skripte, Tests,
    Unterprozesse). Vorher fragte die Funktion nur ``hermes_constants``; im
    Standalone-Betrieb fiel sie auf ``~/.hermes`` zurueck und ``HERMES_HOME``
    war wirkungslos — derselbe Fehler wie in code_intel (Bughunt F12).

    C-12: Der Rueckgabewert wird immer aufgeloest. Vorher blieb ein relatives
    ``HERMES_HOME`` relativ: ``LEGACY_ROOT`` zeigte dann abhaengig vom cwd
    woanders hin, waehrend ``DATA_ROOT`` (``resolve_data_root``) schon absolut
    war. Beide Wurzeln muessen denselben Bezug haben.
    """
    raw = os.environ.get("HERMES_HOME", "").strip()
    if raw:
        return _expand(raw).resolve()
    try:  # noqa: PLC0415 - Host-Modul, im Standalone-Betrieb nicht vorhanden
        from hermes_constants import get_hermes_home
    except Exception:  # noqa: BLE001 - kein Host = Default
        return (Path.home() / ".hermes").resolve()
    try:
        return Path(get_hermes_home()).expanduser().resolve()
    except Exception:  # noqa: BLE001
        return (Path.home() / ".hermes").resolve()


#: Beim Import aufgeloest (wie DATA_ROOT). Tests, die einen anderen Legacy-Store
#: simulieren, setzen das Attribut direkt.
LEGACY_ROOT: Path = legacy_root()


def resolve_data_root() -> Path:
    """Wurzelverzeichnis fuer alle Nutzdaten (Env > plugin-data pro Profil).

    Review #157391 Punkt 4: vorher hartkodiert ``~/.hermes/data/scout``, damit
    teilten sich alle Hermes-Profile einen Store und ``HERMES_HOME`` war
    wirkungslos.
    """
    raw = os.environ.get(ENV_DATA_DIR, "").strip()
    if raw:
        return _expand(raw).resolve()
    return (_hermes_home() / "plugin-data" / PLUGIN_SLUG).resolve()


# Beim Import aufgeloest, damit Import-Zeit-Konstanten in den Domain-Modulen
# funktionieren. Wer zur Laufzeit umschalten will, setzt die Env-Variable vor
# dem Import (so machen es conftest.py und scripts/run_evals.py) oder ruft
# reload_paths().
DATA_ROOT: Path = resolve_data_root()

# Bug-Hunt
BUGHUNT_DIR: Path = DATA_ROOT / "bughunt"
SESSIONS_DIR: Path = BUGHUNT_DIR / "sessions"
EXPORTS_DIR: Path = BUGHUNT_DIR / "exports"
PATTERNS_DIR: Path = BUGHUNT_DIR / "patterns"
CUSTOM_PATTERNS_FILE: Path = PATTERNS_DIR / "custom_patterns.json"

# Research
RESEARCH_DIR: Path = DATA_ROOT / "research"
PLANS_DIR: Path = RESEARCH_DIR / "plans"
RESULTS_DIR: Path = RESEARCH_DIR / "results"
RESEARCH_TRACKER_FILE: Path = RESEARCH_DIR / "_tracker.json"

# Analysis
ANALYSIS_DIR: Path = DATA_ROOT / "analysis"


def _all_dirs() -> tuple[Path, ...]:
    """Aktuelle Verzeichnisliste — bewusst berechnet, nicht als Modul-Konstante.

    Eine Konstante wuerde die Pfade beim Import einfrieren; nach
    ``reload_paths()`` haette ``ensure_dirs()`` dann die alten Verzeichnisse
    angelegt und die neuen gefehlt.
    """
    return (
        BUGHUNT_DIR,
        SESSIONS_DIR,
        EXPORTS_DIR,
        PATTERNS_DIR,
        RESEARCH_DIR,
        PLANS_DIR,
        RESULTS_DIR,
        ANALYSIS_DIR,
    )


def _legacy_belongs_to_home() -> bool:
    """Gehoert ``LEGACY_ROOT`` zu dem Hermes-Home, in dem dieser Prozess laeuft?

    R5-20: Nur dann darf migriert werden. Ein Legacy-Pfad aus einem anderen
    Home (etwa der Default-Store, waehrend ``HERMES_HOME`` auf ein fremdes
    Profil zeigt) wuerde fremde Daten verschieben und am alten Ort loeschen.
    """
    try:
        return LEGACY_ROOT.resolve().is_relative_to(_hermes_home().resolve())
    except (OSError, ValueError):  # pragma: no cover - nur bei kaputten Pfaden
        return False


def migrate_legacy_root() -> Path | None:
    """Verschiebt ``~/.hermes/data/scout`` in die neue Wurzel.

    Ohne Migration waeren nach dem Wechsel auf ``plugin-data`` alle bisherigen
    Sessions und Recherchen unsichtbar. Laeuft nur, wenn kein
    ``SCOUT_DATA_DIR`` gesetzt ist und die alte Wurzel existiert.

    Zwei Wege:

    * Ziel fehlt → das ganze Verzeichnis wird verschoben.
    * Ziel existiert schon (erster Start mit neuem Code, oder ein anderer
      Prozess hat es angelegt) → die fehlenden Dateien werden einzeln
      nachgezogen. Frueher wurde in diesem Fall **nichts** migriert: der
      gesamte Legacy-Store blieb unsichtbar, ohne Warnung (Bughunt: Sessions
      vom 25.11. lagen weiter unter ``data/scout``, waehrend ``plugin-data``
      seit dem 20.11. existierte).

    Gleichnamige Dateien werden nie ueberschrieben — die Datei im Ziel gilt
    als die neuere Quelle und die Legacy-Datei bleibt liegen (samt Warnung),
    damit nichts verloren geht.

    Gibt das neue Verzeichnis zurueck, wenn etwas uebernommen wurde.
    """
    if os.environ.get(ENV_DATA_DIR, "").strip():
        return None
    if not LEGACY_ROOT.is_dir() or LEGACY_ROOT == DATA_ROOT:
        return None
    if not _legacy_belongs_to_home():
        logger.warning(
            "scout: Legacy-Store %s liegt ausserhalb von %s — keine Migration",
            LEGACY_ROOT, _hermes_home(),
        )
        return None
    if not DATA_ROOT.exists():
        try:
            DATA_ROOT.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(LEGACY_ROOT), str(DATA_ROOT))
        except OSError as exc:  # pragma: no cover - nur bei kaputten Rechten
            logger.warning("scout: Migration von %s fehlgeschlagen: %s", LEGACY_ROOT, exc)
            return None
        logger.info("scout: Nutzdaten von %s nach %s verschoben", LEGACY_ROOT, DATA_ROOT)
        return DATA_ROOT

    moved = _merge_legacy_files(LEGACY_ROOT, DATA_ROOT)
    if not moved:
        return None
    logger.info("scout: %d Datei(en) aus %s nach %s nachgezogen", moved, LEGACY_ROOT, DATA_ROOT)
    return DATA_ROOT


def _merge_legacy_files(src_root: Path, dst_root: Path) -> int:
    """Zieht fehlende Dateien aus dem alten Store nach, ohne etwas zu ueberschreiben."""
    moved = 0
    for src in sorted(src_root.rglob("*")):
        if not src.is_file():
            continue
        dst = dst_root / src.relative_to(src_root)
        if dst.exists():
            logger.warning(
                "scout: %s existiert bereits im neuen Store — Legacy-Datei bleibt liegen: %s", dst, src
            )
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            moved += 1
        except OSError as exc:  # pragma: no cover - nur bei kaputten Rechten
            logger.warning("scout: konnte %s nicht uebernehmen: %s", src, exc)

    # Nur leere Verzeichnisse aufraeumen: was wegen Namenskonflikten liegen blieb, bleibt.
    for directory in sorted(
        (p for p in src_root.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True
    ):
        try:
            directory.rmdir()
        except OSError:
            # R12 (C009): bewusst — nicht-leeres Verzeichnis bleibt (Namenskonflikt, siehe oben).
            pass
    try:
        src_root.rmdir()
    except OSError:
        # R12 (C009): bewusst — src_root ist nur leer wenn alles umgezogen wurde.
        pass
    return moved


def ensure_dirs() -> list[Path]:
    """Legt alle Nutzdatenverzeichnisse an. Gibt die angelegten Pfade zurueck."""
    migrate_legacy_root()
    created: list[Path] = []
    for path in _all_dirs():
        try:
            path.mkdir(parents=True, exist_ok=True)
            created.append(path)
        except OSError as exc:  # pragma: no cover - nur bei kaputten Rechten
            logger.warning("scout: konnte %s nicht anlegen: %s", path, exc)
    return created


def describe() -> dict[str, str]:
    """Aktuelle Pfadbelegung — fuer Diagnose und ``--show-paths``."""
    return {
        "data_root": str(DATA_ROOT),
        "sessions": str(SESSIONS_DIR),
        "exports": str(EXPORTS_DIR),
        "custom_patterns": str(CUSTOM_PATTERNS_FILE),
        "research_plans": str(PLANS_DIR),
        "research_results": str(RESULTS_DIR),
        "analysis": str(ANALYSIS_DIR),
        "plugin_dir": str(PLUGIN_DIR),
    }


#: Attributname -> Pfad. Basis fuer reload_paths() und fuer das Nachziehen von
#: Modulen, die die Konstanten per ``from x import y`` kopiert haben.
PATH_ATTRS = (
    "DATA_ROOT",
    "BUGHUNT_DIR",
    "SESSIONS_DIR",
    "EXPORTS_DIR",
    "PATTERNS_DIR",
    "CUSTOM_PATTERNS_FILE",
    "RESEARCH_DIR",
    "PLANS_DIR",
    "RESULTS_DIR",
    "RESEARCH_TRACKER_FILE",
    "ANALYSIS_DIR",
)


def reload_paths() -> dict[str, Path]:
    """Alles neu aus der Env-Variable aufloesen (Wurzel + abgeleitete Pfade).

    Wird von Tests und ``scripts/run_evals.py`` genutzt, wenn die Umschaltung
    erst nach dem Import erfolgt. Module, die die Konstanten kopiert haben,
    muessen ihre Attribute danach selbst nachziehen — deshalb gibt es
    ``PATH_ATTRS`` als Namensliste.
    """
    global DATA_ROOT, BUGHUNT_DIR, SESSIONS_DIR, EXPORTS_DIR, PATTERNS_DIR, CUSTOM_PATTERNS_FILE
    global RESEARCH_DIR, PLANS_DIR, RESULTS_DIR, RESEARCH_TRACKER_FILE, ANALYSIS_DIR
    global LEGACY_ROOT

    DATA_ROOT = resolve_data_root()
    LEGACY_ROOT = legacy_root()
    BUGHUNT_DIR = DATA_ROOT / "bughunt"
    SESSIONS_DIR = BUGHUNT_DIR / "sessions"
    EXPORTS_DIR = BUGHUNT_DIR / "exports"
    PATTERNS_DIR = BUGHUNT_DIR / "patterns"
    CUSTOM_PATTERNS_FILE = PATTERNS_DIR / "custom_patterns.json"
    RESEARCH_DIR = DATA_ROOT / "research"
    PLANS_DIR = RESEARCH_DIR / "plans"
    RESULTS_DIR = RESEARCH_DIR / "results"
    RESEARCH_TRACKER_FILE = RESEARCH_DIR / "_tracker.json"
    ANALYSIS_DIR = DATA_ROOT / "analysis"

    return {name: globals()[name] for name in PATH_ATTRS}
