"""Bug-Hunt Scan Tools — Scan, Verify, Fix + internal helpers."""

import logging
import os
import time
from pathlib import Path

from . import base  # noqa: F401

logger = logging.getLogger(__name__)

try:  # R5-16: dieselbe Normalisierung wie beim Laden (Altbestand: "5")
    from ..core.persistence import _int_or_zero
except ImportError:  # pragma: no cover — Fallback fuer den importlib-Pfad
    def _int_or_zero(value):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

#: Status, die verify auf "verified" setzen darf. Triage-Endzustaende
#: (fixed, false_positive, wont_fix) bleiben unangetastet.
_VERIFIABLE_STATUSES = frozenset({"open", "triaged", "in_progress", "verified"})
#: Endzustaende, die verify nicht mehr anfasst (und die als "settled" zaehlen).
_SETTLED_STATUSES = frozenset({"fixed", "false_positive", "wont_fix"})

#: R4-04: Obergrenze automatischer Findings je Scan-Lauf. Ein Preset-Lauf gegen
#: ein grosses Repo legte sonst Tausende Eintraege an und machte die Session
#: (und jeden Report daraus) unbrauchbar.
MAX_AUTO_FINDINGS = 500

#: R11-11: Verzeichnisse, in denen ein Treffer Test-/Fixture-Kontext hat.
#: Dort ist ein hartcodiertes Secret oder ein subprocess-Aufruf selten ein
#: P0 — trotzdem bleibt der Treffer sichtbar, nur die Severity wird gedeckelt.
_FIXTURE_DIRS = frozenset({
    "tests", "test", "fixtures", "__fixtures__", "testdata", "test_data",
    "spec", "specs", "e2e", "integration_tests", "examples",
})
#: Hoechste Severity, die ein Fixture-Treffer behaelt.
_FIXTURE_SEVERITY_CAP = "P3"


def _is_fixture_file(path: str) -> bool:
    """True, wenn der Pfad in einem Test-/Fixture-Verzeichnis liegt."""
    if not path:
        return False
    p = Path(str(path))
    segments = {part.lower() for part in p.parts[:-1]}
    if segments & _FIXTURE_DIRS:
        return True
    name = p.name.lower()
    # R14-28: das Praefix "test_" deckte auch echte Produktionsmodule
    # (src/test_runner.py, app/test_model.py) und entschaerfte sie auf P3.
    # Ausserhalb eines Testverzeichnisses zaehlen nur eindeutige Endungen.
    if name == "conftest.py" or name.endswith(
        ("_test.py", ".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx")
    ):
        return True
    # (R15-36: hier stand `name.startswith("test_") and bool(segments &
    # _FIXTURE_DIRS)` — die zweite Bedingung war oben schon geprueft, der
    # Ausdruck damit immer False. Entfernt.)
    return False


def _capped_severity(severity: str, path: str) -> str:
    """Deckelt P0/P1 aus Test-/Fixture-Pfaden auf P3 (R11-11).

    Die Pattern-Severity ist kontextfrei: ``S023 Command Injection`` ist P0,
    auch wenn der "Treffer" ein String-Literal in einer Test-Fixture ist. Ohne
    Deckel meldet ein einziger Lauf ueber ``tests/`` 25 P0 und macht jede
    Session-Bilanz unbrauchbar.
    """
    # R14-12: der Deckel griff nur bei P0/P1. C011 ("assert als
    # Production-Check") ist P2 und bestimmte mit 6211 Treffern aus tests/
    # Zaehlung und Cap. Jetzt wird jeder Fixture-Treffer auf P3 gedeckelt;
    # P4/INFO sind bereits schwaecher und bleiben.
    sev = str(severity or "").strip().upper()
    if not _is_fixture_file(path):
        return severity
    if _SEVERITY_ORDER.get(sev, 9) < _SEVERITY_ORDER.get(_FIXTURE_SEVERITY_CAP, 3):
        return _FIXTURE_SEVERITY_CAP
    return severity

# ======================================================================
# Phase 4: Advanced Tools
# ======================================================================

def _resolve_scan_patterns(pattern_ids: list, preset_name: str, fw_list: list, core, scan_path: str | None = None) -> tuple[list, list, dict | None, dict]:  # noqa: E501
    """Löst Preset + Pattern-IDs auf, inkl. Framework-Filterung.

    ``scan_path`` ist das Ziel des Scans — die Framework-Erkennung muss das
    gescannte Projekt sehen, nicht das Plugin-Installverzeichnis.
    """
    scan_path = scan_path or core.PLUGIN_DIR or "."

    # Preset auflösen
    if preset_name:
        try:
            from ..bughunt_patterns import resolve_preset
            preset_ids = resolve_preset(preset_name)
        except (ImportError, ValueError) as e:
            raise ValueError(str(e))
        # B9: das Preset ueberschrieb explizite IDs still. Beides gilt.
        pattern_ids = list(dict.fromkeys(list(pattern_ids) + list(preset_ids)))

    # Framework Auto-Detection
    # C6: eine explizite Auswahl (Preset oder Pattern-IDs) wird ohnehin nicht
    # gefiltert — R19-B1: dann hat die Erkennung nur Anzeigewert und kostet
    # einen Vollwalk je Detector (auf /tmp 149 s). Sie laeuft nur noch, wenn ihr
    # Ergebnis den Filter speist.
    explicit_selection = bool(preset_name) or bool(pattern_ids)
    explicit_fw = bool(fw_list)  # vor der Detection merken
    fw_profile = None
    if not fw_list and not explicit_selection:
        try:
            from scout.shared.framework_detector import FrameworkDetector
            detector = FrameworkDetector(scan_path)
            fw_profile = detector.detect_fast().to_dict()
            fw_frameworks = fw_profile.get("frameworks", {})
            fw_list = []
            for cat_list in fw_frameworks.values():
                for fw in cat_list:
                    n = fw.get("name", "")
                    if n:
                        fw_list.append(n)
        except Exception:
            fw_profile = None

    # C6: Ein explizit gewaehltes Preset oder Pattern-Set darf der Framework-
    # Filter nicht lautlos halbieren (go-backend verlor seine Go-Patterns,
    # medusa-admin endete leer, `all` lieferte 37 von 67). `all` ist ein
    # Vollscan und filtert nie; bei expliziter Auswahl behalten wir alles.
    # R19-B1: ``explicit_selection`` steht jetzt oben bei der Auto-Erkennung.
    # Eine explizit uebergebene frameworks-Liste ist eine Nutzerwahl und
    # filtert weiterhin; `all` und ein explizites Preset tun es nicht. Wichtig:
    # die Auto-Detection fuellt fw_list ebenfalls — deshalb explicit_fw.
    apply_fw_filter = explicit_fw or ((preset_name != "all") and not explicit_selection)

    # Patterns auflösen + Framework-Filter
    resolved = []
    seen_ids: set[str] = set()
    # R21-B4: Kandidaten VOR dem Filter zaehlen. Vorher wurde "applied" ueber
    # die Nachfilter-Menge gerechnet — ein Filter, der 33 von 67 Patterns
    # verwarf, meldete ``applied: false`` (und ein leerer Filter ``true``).
    candidates = 0
    dropped = 0
    for p in pattern_ids:
        pat = core.get_pattern(p)
        if pat:
            if pat.pattern_id not in seen_ids:
                seen_ids.add(pat.pattern_id)
                candidates += 1
                if apply_fw_filter and not _pattern_matches_frameworks(pat, fw_list):
                    dropped += 1
                else:
                    resolved.append(pat)
        else:
            pats = core.get_patterns_by_category(p)
            if pats:
                for pat in pats:
                    if pat.pattern_id in seen_ids:
                        continue
                    # B9: eine Kategorie-ID expandiert zu Patterns, die das
                    # Preset schon enthaelt — ohne Dedupe stand jeder Treffer
                    # doppelt im Ergebnis.
                    seen_ids.add(pat.pattern_id)
                    candidates += 1
                    if apply_fw_filter and not _pattern_matches_frameworks(pat, fw_list):
                        dropped += 1
                        continue
                    resolved.append(pat)

    return (resolved, fw_list, fw_profile,
            {"candidates": candidates, "dropped": dropped})


def _pattern_matches_frameworks(pat, fw_list: list) -> bool:
    """Prüft ob ein Pattern zum Framework-Stack passt."""
    if not fw_list:
        return True
    if not hasattr(pat, 'frameworks') or not pat.frameworks:
        return True
    if pat.frameworks == ["*"]:
        return True
    return any(fw in fw_list for fw in pat.frameworks)


# R14-04: Rang fuer die Cap-Reihenfolge — P0 vor Testrauschen.
_SEVERITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "INFO": 4}


#: R14-17: Defaults fuer den Scan-Aufwand (vorher gab es gar keine Grenze).
_DEFAULT_SCAN_TIMEOUT = 30
_DEFAULT_MAX_FILES = 5000


def _tree_too_large(root: str, max_files: int, deadline: float,
                    detail: dict | None = None) -> tuple[bool, int]:
    """Zaehlt Dateien bis zur Obergrenze; ``(zu_gross, gezaehlt)``.

    ``deadline`` begrenzt die Zaehlung selbst — bei ``~`` oder ``/`` waere ein
    vollstaendiger Walk genauso teuer wie der Scan, den er verhindern soll.
    R19-D4: laeuft die Deadline ab, ist das Ergebnis **unentschieden** (``False``
    plus die bisher gezaehlte Zahl). Der Aufrufer verlor diese Information
    vorher; ueber ``detail["inconclusive"]`` kann er sie in die Antwort heben.
    """
    if detail is None:
        detail = {}
    detail.update({"inconclusive": False, "counted": 0})
    if not os.path.isdir(root):
        return False, 0
    counted = 0
    started = time.monotonic()
    # R15-21: der Walk zaehlte den rohen Baum. Ein Projekt mit node_modules
    # galt damit als zu gross, obwohl grep diese Verzeichnisse ausschliesst und
    # nur ein paar hundert Quelldateien sieht. Dieselben Filter wie der Lauf.
    try:
        from scout.shared.scan_paths import is_excluded_dir, is_excluded_file
    except ImportError:  # pragma: no cover — importlib-Pfad
        def is_excluded_dir(_name: str) -> bool:
            return False

        def is_excluded_file(_name: str) -> bool:
            return False
    for _dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not is_excluded_dir(d)]
        counted += sum(1 for f in filenames if not is_excluded_file(f))
        if counted > max_files:
            detail.update({"inconclusive": False, "counted": counted})
            return True, counted
        if time.monotonic() - started > deadline:
            # unentschieden: nicht blockieren, aber auch nicht als geprueft melden
            detail.update({"inconclusive": True, "counted": counted})
            return False, counted
    detail.update({"inconclusive": False, "counted": counted})
    return False, counted


def _looks_like_command_injection(finding: dict) -> bool:
    """True, wenn der Treffer ein Command-Injection-Muster ist (R14-13).

    R16-01: S010 ("subprocess mit shell=True") ist dasselbe Muster wie S023 und
    lief bisher an der Gegenprobe vorbei — ein Kommentar, der ``shell=True``
    nur erwaehnt, wurde als P0 gespeichert. Titel mit SHELL-Bezug zaehlen
    ebenfalls, damit neue Pattern-IDs nicht wieder durchfallen.
    """
    rule = str(finding.get("pattern_id") or finding.get("rule") or "").upper()
    title = str(finding.get("title") or "").upper()
    if rule.startswith(("S023", "S010")):
        return True
    if "COMMAND INJECTION" in title or "SHELL" in rule:
        return True
    return "SHELL=TRUE" in title or "SHELL INJECTION" in title


def _final_severity(candidate: dict) -> tuple[str, str]:
    """Endgueltige Severity eines Kandidaten — Fixture-Deckel und Gegenprobe.

    R15-05: Severity wurde an zwei Stellen berechnet; die Gegenprobe wirkte nur
    im gespeicherten Finding, Antwort und Summary lasen die Roh-Severity. Beide
    Senken (``_add_auto_findings`` und der zentrale Deckel in ``bug_hunt_scan``)
    rufen jetzt diese Funktion. Rueckgabe: (severity, grund) mit
    grund in {"fixture", "gegenprobe", ""}.
    """
    raw = candidate.get("severity", "")
    severity = _capped_severity(raw, candidate.get("file", ""))
    reason = "fixture" if severity != raw else ""
    if _looks_like_command_injection(candidate):
        try:
            from scout.bughunt.bughunt_hooks import _verify_command_injection
            if not _verify_command_injection(candidate):
                severity = "P3"
                reason = "gegenprobe"
        except ImportError:  # pragma: no cover — importlib-Pfad
            pass
    return severity, reason


def _finalize_candidates(scan_result: dict) -> int:
    """Severity EINMAL je Kandidat bestimmen — Fixture-Deckel und Gegenprobe.

    R16-02: ``_add_auto_findings`` deckelte im Kandidaten-Dict, danach rechnete
    ``bug_hunt_scan`` fuer die Antwort alles noch einmal. Der zweite Lauf las die
    bereits gedeckelte Severity als Rohwert: ``severity_reason`` war leer, der
    Fixture-Zusatz fehlte im Antwort-Text, und jede Fundstelle wurde doppelt
    geoeffnet. Jetzt gibt es genau einen Durchlauf, dessen Ergebnis Antwort und
    Session gemeinsam lesen.

    Rueckgabe: Anzahl der Kandidaten aus Fixture-Pfaden (R15-17: der Zaehler
    gehoert dorthin, wo die Kandidaten entstehen — auch ohne ``auto_add``).
    """
    fixture_count = 0
    for candidate in (scan_result.get("auto_findings") or []):
        if not isinstance(candidate, dict):
            continue
        if _is_fixture_file(candidate.get("file", "")):
            fixture_count += 1
        if "severity_reason" in candidate:
            # R16-02: schon finalisiert — nicht neu rechnen, sonst geht der
            # Grund verloren (die gedeckelte Severity saehe wie ein Rohwert aus).
            continue
        raw = candidate.get("severity", "")
        severity, reason = _final_severity(candidate)
        candidate["severity_raw"] = raw
        candidate["severity"] = severity
        candidate["severity_reason"] = reason
        description = candidate.get("description", "")
        if reason == "gegenprobe":
            candidate["description"] = (
                f"{description} (Gegenprobe: kein shell=True im Code)"
            ).strip()
        elif reason == "fixture":
            candidate["description"] = (
                f"{description} (Fixture-Pfad: Severity {raw} -> {severity})"
            ).strip()
    scan_result["fixture_findings_count"] = fixture_count
    return fixture_count


def _add_auto_findings(session, scan_result: dict, core,
                       max_findings: int = MAX_AUTO_FINDINGS) -> tuple[list, int]:
    """Fügt automatische Findings zur Session hinzu.

    R4-13: gibt ``(ids, duplicates)`` zurück. Vorher zählte der Aufrufer die
    *Versuche* — bei einem Re-Scan meldete der Handler „N Findings erfasst",
    während der Store nichts anlegte.

    R4-04: hoechstens ``max_findings`` je Lauf. Ohne Cap legte ein Preset-Lauf
    gegen das eigene Repo 5264 Findings an (Session 3,7 MB, davon 5058 aus
    einem einzigen Pattern).

    R5-18: der Cap zaehlt **neu angelegte** Findings, nicht Kandidaten. Vorher
    schnitt ``[:max_findings]`` die Kandidatenliste ab, bevor die
    Dublettenpruefung lief: 500 Alt-Dubletten verdrangten jeden neuen Fund
    dauerhaft, obwohl in der Session nichts hinzukam.
    """
    added = []
    duplicates = 0
    created_count = 0
    dropped = 0
    dropped_sev: dict[str, int] = {}
    dropped_patterns: set[str] = set()
    # R7-17: bekannte Eintraege (Session + bereits gepruefte Kandidaten), damit
    # auch Kandidaten hinter dem Cap als Dublette statt als "abgeschnitten"
    # klassifiziert werden.
    # R14-15: die Dublettenpruefung lief fuer jeden Kandidaten linear ueber
    # alle bekannten Findings (O(n^2), 5,3 s bei 5000 Kandidaten). Jetzt ein
    # Index nach (file, line, pattern_id); is_same_finding laeuft nur noch
    # ueber die Kandidaten an derselben Fundstelle.
    known_index: dict[tuple, list[dict]] = {}

    def _index_key(d: dict) -> tuple:
        return (d.get("file") or "", d.get("line") or 0, str(d.get("pattern_id") or ""))

    for _f in session.findings:
        if isinstance(_f, dict):
            known_index.setdefault(_index_key(_f), []).append(_f)
    try:
        from scout.bughunt.core.model import is_same_finding
    except ImportError:  # pragma: no cover — importlib-Fallback
        is_same_finding = None
    # R14-04: der Cap lief in Kandidatenreihenfolge — Testrauschen (C011)
    # verdrangte P0 aus Patterns, die spaeter im Preset stehen. Jetzt zuerst
    # die schweren Kandidaten.
    candidates = list(scan_result.get("auto_findings") or [])
    candidates.sort(key=lambda f: _SEVERITY_ORDER.get(str(f.get("severity")), 9))
    for f_data in candidates:
        # R16-02: ist der Kandidat schon finalisiert (``_finalize_candidates``),
        # wird der Wert uebernommen statt neu gerechnet.
        if "severity_reason" in f_data:
            severity = f_data.get("severity", "")
            description = f_data.get("description", "")
        else:
            raw_severity = f_data.get("severity", "")
            severity, cap_reason = _final_severity(f_data)
            # R15-05: die finale Severity zurueck in den Kandidaten, damit Antwort,
            # Summary und Session dieselbe Zahl nennen.
            f_data["severity"] = severity
            f_data["severity_reason"] = cap_reason
            f_data["severity_raw"] = raw_severity
            description = f_data.get("description", "")
            # R15-18: nur der Grund, der tatsaechlich gegriffen hat, kommt in den
            # Text — vorher stand bei einem Gegenprobe-Fund zusaetzlich
            # "Fixture-Pfad", obwohl die Datei in src/ lag.
            if cap_reason == "gegenprobe":
                description = (
                    f"{description} (Gegenprobe: kein shell=True im Code)"
                ).strip()
            elif cap_reason == "fixture":
                description = (
                    f"{description} (Fixture-Pfad: Severity {raw_severity} -> {severity})"
                ).strip()
        f = core.Finding(
            title=f_data["title"],
            severity=severity,
            category=f_data.get("category", "other"),
            file=f_data.get("file", ""),
            line=f_data.get("line", 0),
            column=f_data.get("column", 0),
            evidence=f_data.get("evidence", ""),
            pattern_id=f_data.get("pattern_id", ""),
            description=description,
            suggested_fix=f_data.get("suggested_fix", ""),
        )
        # R7-17: die Dublettenpruefung laeuft fuer ALLE Kandidaten. Vorher
        # brach die Schleife am Cap ab; die nicht mehr geprueften Kandidaten
        # landeten als "findings_truncated" in der Antwort, obwohl ein Teil
        # davon nur Dubletten war (60 unique + 40 dup, cap 60 → truncated=40).
        twin = None
        f_dict = f.to_dict()
        bucket = known_index.setdefault(_index_key(f_dict), [])
        if is_same_finding is not None:
            twin = next((x for x in bucket if is_same_finding(x, f_dict)), None)
        if twin is not None:
            duplicates += 1
            added.append(twin.get("id"))
            continue
        if created_count >= max_findings:
            # R5-18: der Cap zaehlt neu angelegte Findings, nicht Kandidaten.
            # R7-17: trotzdem als bekannt merken, damit ein spaeterer Zwilling
            # als Dublette und nicht als abgeschnitten gilt.
            bucket.append(f_dict)
            dropped += 1
            dropped_sev[severity] = dropped_sev.get(severity, 0) + 1
            dropped_patterns.add(str(f_data.get("pattern_id") or "?"))
            continue
        fid, created = session.add_finding_unique(f)
        added.append(fid)          # Versuche — der Report rechnet Dubletten heraus
        if created:
            created_count += 1
            bucket.append(f_dict)
        else:
            duplicates += 1
    if added:
        core.save_session(session)
    # R14-03: was der Cap weglies, wird nach Severity und Pattern benannt —
    # vorher nannte findings_truncated nur eine Zahl.
    # R14-12: wie viele Kandidaten aus Fixture-Pfaden kamen — die Zahl wird
    # getrennt ausgewiesen, statt die Session-Bilanz zu dominieren.
    # R16-02: gesetzt von ``_finalize_candidates`` (gilt auch ohne auto_add).
    # Direktaufrufe von ``_add_auto_findings`` (Tests) setzen den Wert hier.
    if "fixture_findings_count" not in scan_result:
        scan_result["fixture_findings_count"] = sum(
            1 for f in candidates if _is_fixture_file(f.get("file", "")))
    # R16-16: die Summary nennt, was gespeichert wurde — nicht die Kandidaten.
    scan_result["created_count"] = created_count
    scan_result["cap_dropped"] = {
        "count": dropped,
        "by_severity": dropped_sev,
        "patterns": sorted(dropped_patterns),
    }
    return added, duplicates


def _build_scan_result(session_id: str, pattern_ids: list, resolved: list,
                        added_findings: list, scan_result: dict,
                        summary: str, fw_profile: dict | None,
                        fw_list: list, duplicates: int = 0,
                        auto_add: bool = True) -> dict:
    """Baut das Ergebnis-Dict für den Scan."""
    # `added_findings` enthaelt Versuche (inkl. Dubletten), s. R4-13.
    created = max(0, len(added_findings) - duplicates)
    auto_total = _int_or_zero(scan_result.get("auto_count"))
    if not auto_total:
        auto_total = len(scan_result.get("auto_findings") or [])
    # R5-38: bei auto_add_findings=false wurde nichts gespeichert — das ist
    # kein "abgeschnitten". findings_truncated meldet nur den Cap; wie viele
    # Treffer bewusst nicht gespeichert wurden, steht in einem eigenen Feld.
    # R7-17: truncated ist die Restmenge aus eindeutig neuen, nicht gespeicherten
    # Kandidaten — nicht "auto_total minus Versuche". Dubletten zaehlen nicht
    # mehr als abgeschnitten (60 unique + 40 dup, cap 60 → truncated=0).
    truncated = max(0, auto_total - duplicates - created) if auto_add else 0
    not_stored = 0 if auto_add else auto_total
    result = {
        "session_id": base.short_arg(session_id, limit=200),
        "patterns_requested": pattern_ids,
        "patterns_resolved": [
            p.pattern_id if hasattr(p, 'pattern_id') else p.get('pattern_id')
            for p in resolved
        ],
        # R4-13: Bestand, nicht Versuche. Ein Re-Scan legt nichts an und darf
        # nicht wie ein neuer Fund aussehen; die Dubletten stehen daneben.
        "auto_findings_count": created,
        "duplicates": duplicates,
        # R4-04/R5-18/R5-38: was der Cap weggelassen hat, wird benannt statt
        # verschwiegen — und nur der Cap, nicht "auto_add war aus".
        "findings_truncated": truncated,
        # R14-12: Fixture-Treffer getrennt ausweisen.
        "fixture_findings_count": _int_or_zero(scan_result.get("fixture_findings_count")),
        "findings_truncated_by_severity": (
            (scan_result.get("cap_dropped") or {}).get("by_severity") or {}
        ),
        "findings_truncated_patterns": (
            (scan_result.get("cap_dropped") or {}).get("patterns") or []
        ),
        "auto_findings_not_stored": not_stored,
        "auto_findings": list(scan_result["auto_findings"])[:20],
        # R11/S2-04: die Antwort listet hoechstens 20 Kandidaten, die Summary
        # nannte aber die volle Zahl — die Differenz war unsichtbar.
        "auto_findings_omitted": max(0, len(scan_result.get("auto_findings") or []) - 20),
        # R9-34: Notizen zum Lauf (automatisch erfasst) getrennt von den
        # echten Handlungsauftraegen — vorher zaehlten beide als "manuell".
        "scan_notes": scan_result.get("scan_notes") or [],
        "manual_scan_instructions": scan_result["manual_instructions"],
        # R4-19: Statuskanal durchreichen. `incomplete` ist die Kurzfassung
        # fuer Aufrufer, die die Details nicht auswerten wollen.
        "scan_status": scan_result.get("scan_status") or {},
        # R14-16: ein Cap, der 18.618 von 19.118 Treffern verwirft, ist
        # unvollstaendig — vorher kam `incomplete` nur aus scan_status.
        "incomplete": bool(scan_result.get("scan_status")) or truncated > 0,
        "summary": summary,
        "instruction": (
            f"Automatische Scans: {created} Findings erfasst"
            + (f" ({duplicates} Dubletten uebersprungen)" if duplicates else "")
            + (f" ({auto_total} Treffer nicht gespeichert, "
               f"auto_add_findings=false)" if not auto_add else "")
            + f". Manuelle Scans: {len(scan_result['manual_instructions'])} offen.\n"
            f"Nutze bughunt(op='list', session_id='{base.short_arg(session_id)}') für Details."
        ),
    }
    if fw_profile:
        resolved_fw = list(fw_list) if isinstance(fw_list, list) else []
        result["frameworks"] = {
            cat: [fw["name"] for fw in fws]
            for cat, fws in fw_profile.get("frameworks", {}).items()
        }
        result["framework_warning"] = (
            f"{len(result['patterns_resolved'])} Patterns aktiv für erkannten Stack"
            if resolved_fw else "Kein Framework erkannt — alle generischen Patterns geladen"
        )
    return result


def bug_hunt_scan(args: dict, **kwargs) -> str:
    """Run automated scans using pattern library.

    Features:
    - **grep patterns**: Automatische Ausführung via Scan-Runner
    - **code_search/code_diagnostics**: Instructions (benötigt Hermes-Tools)
    - auto_add_findings: Findings automatisch zur Session hinzufügen (Default: True)
    """
    core = base._get_core()
    session_id = str(args.get("session_id") or "").strip()
    if not session_id:
        return base._err("session_id ist erforderlich")
    session = core.load_session(session_id)
    if not session:
        return base._err(f"Session {base.short_arg(session_id)} nicht gefunden")
    pattern_ids = args.get("patterns", [])
    # R11/S2-03: ein Skalar ("security") wurde von list() zeichenweise
    # zerlegt und dann als unbekannte ID gemeldet, obwohl die Kategorie
    # existiert. Erst typnormalisieren, dann aufloesen.
    if isinstance(pattern_ids, str):
        pattern_ids = [pattern_ids]
    elif pattern_ids is None:
        pattern_ids = []
    elif not isinstance(pattern_ids, (list, tuple, set)):
        pattern_ids = [pattern_ids]
    pattern_ids = [str(p).strip() for p in pattern_ids if str(p).strip()]
    preset_name = str(args.get("preset", "") or "").strip()
    if not pattern_ids and not preset_name:
        # Ohne diese Pruefung war die Preset-Faehigkeit tot: der Dispatcher
        # verlangte 'patterns', das Preset greift aber nur ohne Pattern-Liste.
        return base._err("patterns oder preset erforderlich")
    scan_path = str(args.get("path") or session.project or "").strip()
    scan_path = os.path.expanduser(scan_path)
    if not scan_path:
        return base._err("Scan-Pfad ist leer (weder path noch session.project gesetzt)")
    auto_add = args.get("auto_add_findings", True)
    # R14-06: derselbe Vertrag wie bug_hunt_finding — in eine geschlossene
    # Session schreibt kein Scan. Vorher umging auto_add_findings=true den
    # Guard und legte Findings in einer Session ab, die der Report ignoriert.
    if auto_add and str(getattr(session, "status", "open")) != "open":
        return base._err(
            f"Session {base.short_arg(session_id)} ist geschlossen "
            f"(seit {getattr(session, 'closed_at', None) or 'unbekannt'}). "
            "Automatische Findings brauchen eine offene Session: "
            "bughunt(op='start', project=...)."
        )
    fw_list = args.get("frameworks", [])

    # R19-B1: Validierung VOR der Pattern-Aufloesung. ``_resolve_scan_patterns``
    # startet die Framework-Erkennung (je Detector ein eigener ``rglob`` ohne
    # Deadline). Vorher lief die Erkennung vor jeder Pruefung: ein Tippfehler in
    # ``patterns`` kostete auf ``/tmp`` 149 s trotz ``timeout=1``, und
    # ``max_files`` griff ebenfalls erst danach.
    try:
        timeout = int(args.get("timeout") or _DEFAULT_SCAN_TIMEOUT)
    except (TypeError, ValueError):
        return base._err("timeout muss eine ganze Zahl sein")
    # R15-08: das Schema deckelt nur im Dispatcher; ein direkter Aufruf mit
    # timeout=1e9 liess subprocess mit OverflowError sterben.
    timeout = max(1, min(300, timeout))
    raw_max_files = args.get("max_files")
    try:
        # R15-22: 0 und -1 sind "gesetzt", nicht "fehlt" — `or` machte aus 0
        # still den Default, weshalb nur -1 als Wertfehler auffiel.
        max_files = (int(raw_max_files) if raw_max_files not in (None, "")
                     else _DEFAULT_MAX_FILES)
    except (TypeError, ValueError):
        return base._err("max_files muss eine ganze Zahl sein")
    # R15-22: max_files=-1 ergab die unsinnige Meldung ">-1 Dateien".
    if max_files < 1:
        return base._err("max_files muss mindestens 1 sein")

    # R14-17: ein Scan auf '~' oder '/' lief ueber den ganzen Baum — 60 s ohne
    # Zwischenmeldung und ohne Ergebnis. Die Obergrenze wird VOR dem Lauf
    # geprueft; der Walk selbst hat ein eigenes Budget.
    # R19-D4: ``inconclusive`` heisst, die Zaehlung lief in ihre Deadline — die
    # Obergrenze ist dann unbewiesen und das steht in der Antwort.
    # Patterns auflösen (Preset + Framework-Filter) — R20-B5: VOR dem
    # Zaehlwalk. Ein Tippfehler in ``patterns`` kostete sonst den vollen Walk
    # (gemessen 4,13 s auf 300k Dateien), obwohl feststand, dass nichts zu
    # scannen ist.
    try:
        resolved, fw_list, fw_profile, fw_stats = _resolve_scan_patterns(
            pattern_ids, preset_name, fw_list, core, scan_path
        )
    except ValueError as e:
        return base._err(str(e))

    if not resolved:
        return base._err(f"Keine Patterns gefunden für: {pattern_ids}")

    count_detail: dict = {}
    too_big, counted = _tree_too_large(scan_path, max_files,
                                       deadline=min(timeout, 10),
                                       detail=count_detail)
    if too_big:
        return base._err(
            f"Scan-Pfad ist zu gross (>{max_files} Dateien, gezaehlt {counted}). "
            "Bitte ein Unterverzeichnis scannen oder max_files erhoehen."
        )

    # Scan-Runner für grep-basierte Patterns
    try:
        from .. import bughunt_scanrunner as runner
    except ImportError:
        import bughunt_scanrunner as runner

    pattern_dicts = [p.to_dict() if hasattr(p, 'to_dict') else p.__dict__ for p in resolved]
    # R15-01: der Runner darf das Werkzeug nicht mit einer Ausnahme verlassen.
    # Ein Fehler dort heisst "Scan unvollstaendig", nicht "kein Ergebnis".
    try:
        scan_result = runner.batch_grep_scans(pattern_dicts, scan_path, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 — Werkzeuggrenze
        logger.warning("batch_grep_scans fehlgeschlagen: %s", exc, exc_info=True)
        return base._err(
            f"Scan-Lauf abgebrochen: {type(exc).__name__}: {exc}"
        )

    # R11-13: ein nicht existierender Pfad lief durch beide Engines und endete
    # als "status: ok / keine Treffer" — ein Ausfall sah wie ein sauberes
    # Ergebnis aus. Die Pruefung steht nach dem Lauf, damit sie das tatsaechliche
    # Ergebnis bewertet (und nicht jeden gemockten Test pfadvalidierend macht).
    # R14-07: eine Datei als Projektpfad lief durch und meldete
    # "keine Treffer" — die Patterns matchen Globs auf Baeume, das war eine
    # falsche Sauberkeitsaussage.
    # R16-06: der frueher hier ausgewertete Opt-in ``allow_file`` war nie im
    # Schema (8-Parameter-Limit) und damit fuer Schema-Leser unerreichbar. Der
    # Zweig ist entfernt; die Meldung nennt den einzigen Weg.
    if os.path.exists(scan_path) and not os.path.isdir(scan_path):
        return base._err(
            f"Scan-Pfad ist eine Datei, erwartet wird ein Projektverzeichnis: "
            f"{scan_path}. Pattern-Globs matchen Verzeichnisbaeume; bitte das "
            "Verzeichnis scannen."
        )
    if not os.path.exists(scan_path) and not (scan_result.get("auto_findings") or []):
        return base._err(
            f"Scan-Pfad existiert nicht: {scan_path} — keine Aussage möglich. "
            "Tippfehler oder Session mit unexpandiertem Pfad (z.B. '~')?"
        )

    # Auto-Findings
    # R16-02: Severity + Grund EINMAL je Kandidat (Antwort und Session lesen
    # dasselbe); danach speichert _add_auto_findings nur noch.
    _finalize_candidates(scan_result)
    added_findings = []
    duplicates = 0
    if auto_add:
        added_findings, duplicates = _add_auto_findings(session, scan_result, core)

    session.scan_count = _int_or_zero(session.scan_count) + 1
    core.save_session(session)

    # R14-03: Severity wird EINMAL zentral gedeckelt (`_finalize_candidates`,
    # oben vor dem Speichern). Vorher baute die Summary ihre Zahlen aus den
    # Roh-Severities, waehrend _add_auto_findings erst beim Speichern deckelte —
    # eine Antwort nannte 41 P0, die Session hatte 2.
    # R15-17: der Fixture-Zaehler wird dort gesetzt, wo die Kandidaten entstehen;
    # R16-02: der zweite Durchlauf entfaellt (er loeschte `severity_reason`).
    summary = runner.get_scan_summary(scan_result)
    result = _build_scan_result(
        session_id, pattern_ids, resolved, added_findings,
        scan_result, summary, fw_profile, fw_list, duplicates,
        auto_add=auto_add,
    )
    # R19-D4: die Dateizahl wurde nie geprueft (Zaehl-Deadline) — das gehoert
    # in die Antwort, nicht ins stille Nichts.
    # R20-B8: der Schluessel existierte nur im Fehlerfall (immer False).
    result["max_files_checked"] = not count_detail.get("inconclusive")
    if fw_list:
        # R20-B4/R21-B4: ``applied`` heisst "der Filter hat Patterns
        # entfernt" — vorher wurde es ueber die Nachfilter-Menge gerechnet und
        # war genau invertiert (leerer Filter -> true, Filter mit 33 von 67
        # verworfen -> false).
        result["frameworks_filter"] = {
            "frameworks": fw_list,
            "applied": fw_stats["dropped"] > 0,
            "candidates": fw_stats["candidates"],
            "dropped": fw_stats["dropped"],
        }
    if count_detail.get("inconclusive"):
        result["files_counted"] = count_detail.get("counted", 0)
        result["incomplete"] = True
    # R4-13: der Bestand der Session steht getrennt von "in diesem Lauf neu".
    result["auto_findings_in_session"] = len(session.findings)
    # R14-07: effektiver Pfad + Herkunft, damit ein stiller Fallback auf
    # session.project nachvollziehbar ist.
    result["scan_path"] = scan_path
    result["scan_path_source"] = (
        "arg" if str(args.get("path") or "").strip() else "session_project")
    out = base._ok(result)
    # R14-16: `status: partial` macht die Unvollstaendigkeit fuer Aufrufer
    # sichtbar, die nur auf `status == "ok"` pruefen.
    if result.get("incomplete") and isinstance(out, str):
        import json as _json

        data = _json.loads(out)
        data["status"] = "partial"
        return _json.dumps(data, ensure_ascii=False)
    return out


def bug_hunt_verify(args: dict, **kwargs) -> str:
    """Verify if a finding's bug still exists."""
    core = base._get_core()
    session_id = str(args.get("session_id") or "").strip()
    finding_id = str(args.get("finding_id") or "").strip()
    if not session_id:
        return base._err("session_id ist erforderlich")
    if not finding_id:
        return base._err("finding_id ist erforderlich")
    session = core.load_session(session_id)
    if not session:
        return base._err(f"Session {base.short_arg(session_id)} nicht gefunden")
    finding = None
    for f in session.findings:
        if f.get("id") == finding_id:
            finding = f
            break
    if not finding:
        return base._err(
            f"Finding {base.short_arg(finding_id)} nicht in Session "
            f"{base.short_arg(session_id)}")
    pattern_id = finding.get("pattern_id", "")
    file_path = finding.get("file", "")
    parts = []
    if file_path:
        parts.append(f"Lies Code um Zeile {finding.get('line', 0)} in {file_path} mit read_file()")
    if pattern_id:
        pattern = core.get_pattern(pattern_id)
        if pattern:
            parts.append(f"Führe code_search(pattern={pattern.scan_query!r}) aus")

    # Status tatsaechlich setzen: vorher blieb das Finding 'open', obwohl das
    # Schema eine Verifikation verspricht und der Agent sich darauf verlaesst.
    # B1: Triage-Entscheidungen sind Endzustaende. "fixed"/"false_positive"/
    # "wont_fix" duerfen nicht auf "verified" zurueckfallen — vorher geschahen
    # genau das, auch auf geschlossenen Sessions.
    current_status = str(finding.get("status") or "open")
    status_changed = False
    if current_status in _VERIFIABLE_STATUSES and current_status != "verified":
        if session.update_finding(finding_id, {"status": "verified"}):
            core.save_session(session)
            status_changed = True
            finding = next(
                (f for f in session.findings if f.get("id") == finding_id), finding)

    # Zaehlsemantik: verified + remaining + settled == total. Vorher fehlten
    # terminale Findings in jeder Summe, ein Agent sah einen Fehlbetrag.
    # R7-14: remaining war eine Whitelist (open/triaged/in_progress). Ein
    # nicht-kanonischer Status ("resolved", "") fiel aus allen drei Mengen —
    # 1+3+3 bei total 8. Die Restmenge schliesst ihn jetzt ein.
    verified_count = sum(1 for f in session.findings if f.get("status") == "verified")
    settled_findings = sum(
        1 for f in session.findings
        if f.get("status") in _SETTLED_STATUSES)
    canonical_open = sum(
        1 for f in session.findings
        if f.get("status") in ("open", "triaged", "in_progress"))
    remaining_open = max(0, len(session.findings) - verified_count - settled_findings)
    return base._ok({
        "finding_id": finding_id, "finding": finding,
        # 'status' ist im Antwort-Envelope bereits 'ok' — der Finding-Status
        # braucht einen eigenen Schluessel.
        "finding_status": finding.get("status"),
        # true nur, wenn der Status tatsaechlich geschrieben wurde.
        "verify_applied": status_changed,
        "settled_findings": settled_findings,
        "verified_findings": verified_count,
        "remaining_open": remaining_open,
        # R7-14: nicht-kanonische Status, die in remaining_open stecken.
        "other_findings": max(0, remaining_open - canonical_open),
        "total_findings": len(session.findings),
        "instruction": " | ".join(parts) if parts else "Manuelle Prüfung nötig.",
    })


# ======================================================================
# bug_hunt_fix — Auto-Fix via Subagent
# ======================================================================

def bug_hunt_fix(args: dict, **kwargs) -> str:
    """Generate an auto-fix prompt for a bug finding.

    Returns a fix_prompt that the agent can pass to delegate_task()
    for automatic bug fixing. Supports both Finding-pattern and
    manual fix instructions.
    """
    core = base._get_core()
    session_id = str(args.get("session_id") or "").strip()
    if not session_id:
        return base._err("session_id ist erforderlich")
    finding_id = str(args.get("finding_id") or "").strip()
    if not finding_id:
        return base._err("finding_id ist erforderlich")
    fix_override = args.get("fix_instruction", "")

    session = core.load_session(session_id)
    if not session:
        return base._err(f"Session {base.short_arg(session_id)} nicht gefunden")

    # Finding in der Session suchen
    finding = None
    for f in session.findings:
        if f.get("id") == finding_id:
            finding = f
            break
    if not finding:
        return base._err(
            f"Finding {base.short_arg(finding_id)} nicht in Session "
            f"{base.short_arg(session_id)}")

    # Pattern laden (falls vorhanden)
    pattern = None
    pattern_id = finding.get("pattern_id", "")
    if pattern_id:
        pattern_obj = core.get_pattern(pattern_id)
        if pattern_obj:
            pattern = pattern_obj.to_dict() if hasattr(pattern_obj, 'to_dict') else pattern_obj.__dict__  # noqa: E501

    # Fix-Instruction überschreiben falls manuell angegeben
    saved = False
    if fix_override:
        finding["suggested_fix"] = fix_override
        # B11: der Override stand bisher nur im Prompt und war nach dem Turn
        # weg. `fix` aendert den Status bewusst NICHT — gefixt ist erst, was
        # der Agent getan und per triage(status='fixed') gemeldet hat.
        core.save_session(session)
        saved = True

    # Prompt bauen
    fix_mod = base._get_fix_mod()
    prompt = fix_mod.build_fix_prompt(finding, pattern, project_root=session.project)

    return base._ok({
        "session_id": base.short_arg(session_id, limit=200),
        "finding_id": finding_id,
        "pattern_id": pattern_id,
        "title": finding.get("title", ""),
        "severity": finding.get("severity", "P2"),
        "file": finding.get("file", ""),
        "line": finding.get("line", 0),
        # Nicht `status`: das ist der Erfolgsstatus der Antwort (base._ok).
        "finding_status": finding.get("status", "open"),
        "suggested_fix_saved": saved,
        "fix_prompt": prompt,
        "instruction": (
            f"Führe delegate_task(goal=fix_prompt) aus, um den Fix automatisch "
            f"anzuwenden. Danach den Status setzen: bug_hunt_triage("
            f"session_id='{base.short_arg(session_id)}', "
            f"finding_ids=['{base.short_arg(finding_id)}'], "
            f"status='fixed')."
        ),
    })
