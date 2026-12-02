#!/usr/bin/env python3
"""Gate fuer die Honcho-zu-fts5-migration im scout-Plugin.

    gate_memory_migration.py --check      Ist-Zustand pruefen (Exit 0 = sauber)
    gate_memory_migration.py --selftest   das Gate selbst pruefen (Fixture-Baum)

Geprueft werden:
1. Kein ``honcho`` mehr im Produktivcode (CHANGELOG = Historie, erlaubt).
2. ``shared/memory.py`` existiert und exportiert ``on_session_end``.
3. Keine Antwort-Instruktion nennt ``honcho_search``/``honcho_reasoning``/
   ``honcho_conclude``.

``--check`` ist fuer den Abschluss der Migration gedacht (m6). ``--selftest``
baut sich einen Fixture-Baum und prueft, dass das Gate Verstoesse wirklich
findet — ein Gate, das nie rot wird, ist kein Gate.
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", "build", "dist", "node_modules",
             ".pytest_cache", ".mypy_cache", ".ruff_cache"}
CODE_SUFFIXES = {".py"}
DOC_SUFFIXES = {".md", ".yaml", ".yml", ".json"}
#: Suffixlose Textdateien (Hooks, Ignore-Dateien) werden ebenfalls geprueft —
#: dort stand nach der Migration noch der geloeschte Modulpfad.
EXTRA_FILES = {".gitignore", "scripts/pre-commit-hook", ".githooks/pre-commit"}
HISTORY_FILES = {"CHANGELOG.md"}
#: Eingebettete Historie: die README zitiert die letzten CHANGELOG-Eintraege.
#: Nur dieser Abschnitt ist Historie — der Rest der Datei wird weiter geprueft,
#: sonst waere die README ein unbefristeter Freipass.
HISTORY_SECTIONS = {"README.md": ("### Recent Changelog", "<!-- END README_AUTO -->")}
#: Pfadgenau, nicht per Dateiname: ein coverage.json in einem Unterordner
#: waere sonst ein Freipass.
ARTIFACT_PATHS = {"coverage.json", ".coverage"}
#: Das Gate nennt die Marker-Konstante und honcho in seinen Fixtures selbst.
SELF_FILES = {"scripts/gate_memory_migration.py"}
#: Dateien mit diesem Marker in den ersten Zeilen gelten als
#: Migrationsdokumentation (Modul-Docstring, Inventur) und werden uebersprungen.
ALLOW_MARKER = "gate-allow-honcho"
ALLOW_MARKER_HEAD = 5

HONCHO = re.compile(r"honcho", re.I)
# Alle honcho_*-Toolnamen, nicht nur die drei bekannten.
HONCHO_TOOL = re.compile(r"honcho_[a-z_]+")


def _allowlisted(path: Path) -> bool:
    """Nur der Dateikopf zaehlt — ein beilaeufiger Marker in Zeile 548 nicht."""
    try:
        head = path.read_text(encoding="utf-8", errors="replace").splitlines()[:ALLOW_MARKER_HEAD]
    except OSError:
        return False
    return any(ALLOW_MARKER in line for line in head)


def _history_span(rel: str, lines: list[str]) -> tuple[int, int]:
    """1-basierter Zeilenbereich, der als eingebettete Historie gilt."""
    spec = HISTORY_SECTIONS.get(rel)
    if not spec:
        return (0, 0)
    start_marker, end_marker = spec
    start = end = 0
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if not start and stripped == start_marker:
            start = number
        elif start and not end and stripped == end_marker:
            end = number
            break
    if start and not end:
        end = len(lines)
    return (start, end)


def _iter(root: Path, suffixes: set[str]):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.suffix.lower() in suffixes:
            yield path


def scan(root: Path, *, check_memory_module: bool = False) -> list[dict]:
    """Alle Verstoesse im Baum. Leere Liste = sauber."""
    violations: list[dict] = []

    for path in _iter(root, CODE_SUFFIXES):
        rel = str(path.relative_to(root))
        if (path.name in HISTORY_FILES or rel in ARTIFACT_PATHS
                or rel in SELF_FILES or _allowlisted(path)):
            continue
        if HONCHO.search(path.name):
            violations.append({"file": rel, "line": 0, "kind": "filename",
                               "text": "Dateiname nennt honcho"})
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if HONCHO.search(line):
                violations.append({"file": rel, "line": number, "kind": "code",
                                   "text": line.strip()[:140]})

    for path in _iter(root, DOC_SUFFIXES):
        rel = str(path.relative_to(root))
        if (path.name in HISTORY_FILES or rel in ARTIFACT_PATHS
                or rel in SELF_FILES or _allowlisted(path)):
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        skip_from, skip_to = _history_span(rel, lines)
        for number, line in enumerate(lines, 1):
            if skip_from <= number <= skip_to:
                continue
            if HONCHO_TOOL.search(line):
                violations.append({"file": rel, "line": number, "kind": "instruction",
                                   "text": line.strip()[:140]})

    for name in sorted(EXTRA_FILES):
        path = root / name
        if not path.is_file() or _allowlisted(path):
            continue
        for number, line in enumerate(
                path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if HONCHO.search(line):
                violations.append({"file": name, "line": number, "kind": "config",
                                   "text": line.strip()[:140]})

    if check_memory_module:
        memory_py = root / "shared" / "memory.py"
        if not memory_py.is_file():
            violations.append({"file": "shared/memory.py", "line": 0,
                               "kind": "missing", "text": "Modul fehlt"})
        else:
            text = memory_py.read_text(encoding="utf-8", errors="replace")
            if "def on_session_end" not in text:
                violations.append({"file": "shared/memory.py", "line": 0,
                                   "kind": "missing", "text": "on_session_end fehlt"})

        # Positivpruefung: der Hook muss auch verdrahtet sein. Ohne sie bleibt
        # ein Modul gruen, das niemand aufruft — genau der alte Fehler.
        init_py = root / "__init__.py"
        if init_py.is_file():
            init_text = init_py.read_text(encoding="utf-8", errors="replace")
            if "memory_mod.on_session_end" not in init_text:
                violations.append({"file": "__init__.py", "line": 0, "kind": "wiring",
                                   "text": "memory_mod.on_session_end nicht registriert"})

    return violations


def _selftest() -> int:
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "shared").mkdir()
        (root / "shared" / "honcho.py").write_text("import honcho\n", encoding="utf-8")
        (root / "shared" / "legacy.py").write_text("from scout.shared.honcho import z\n", encoding="utf-8")
        (root / "shared" / "clean.py").write_text("import json\n", encoding="utf-8")
        (root / "CHANGELOG.md").write_text("honcho wurde ersetzt\n", encoding="utf-8")
        (root / "skills").mkdir()
        (root / "skills" / "SKILL.md").write_text("Nutze honcho_search(query=...)\n", encoding="utf-8")
        # Migrationsdokumentation mit Marker: darf honcho nennen
        (root / "shared" / "allowed.py").write_text(
            '"""gate-allow-honcho: dokumentiert den Vorgaenger."""\nimport honcho\n',
            encoding="utf-8")
        # Marker erst in Zeile 10: zaehlt NICHT als Freistellung
        (root / "shared" / "late_marker.py").write_text(
            "\n" * 9 + '"""gate-allow-honcho: zu spaet, kein Freipass."""\nimport honcho\n',
            encoding="utf-8")
        # Suffixlose Konfigurationsdatei mit totem Modulpfad
        (root / ".gitignore").write_text("**/honcho_cache.json\n", encoding="utf-8")
        # README: der eingebettete Changelog ist Historie, der Text davor nicht.
        (root / "README.md").write_text(
            "# Scout\n\n"
            "Empfohlen: honcho_search(query=...) — veraltet.\n\n"
            "### Recent Changelog\n\n"
            "honcho_conclude schrieb nichts, honcho_search existiert nicht mehr.\n"
            "<!-- END README_AUTO -->\n",
            encoding="utf-8")

        found = scan(root)
        kinds = sorted((v["kind"], v["file"]) for v in found)
        expected = [
            ("code", "shared/honcho.py"),
            ("code", "shared/late_marker.py"),
            ("code", "shared/late_marker.py"),
            ("code", "shared/legacy.py"),
            ("config", ".gitignore"),
            ("filename", "shared/honcho.py"),
            ("instruction", "README.md"),
            ("instruction", "skills/SKILL.md"),
        ]
        if kinds != expected:
            failures.append(f"Fixture-Baum: erwartet {expected}, gefunden {kinds}")

        # CHANGELOG darf honcho nennen, aber keine Tool-Namen in der Doku-Regel
        if any(v["file"] == "CHANGELOG.md" for v in found):
            failures.append("CHANGELOG wurde als Verstoss gemeldet (Historie ist erlaubt)")

        # Datei mit Marker ist Migrationsdokumentation und bleibt erlaubt
        if any(v["file"] == "shared/allowed.py" for v in found):
            failures.append("Datei mit gate-allow-honcho-Marker wurde gemeldet")

        # check_memory_module muss ein fehlendes Modul finden
        strict = scan(root, check_memory_module=True)
        if not any(v["kind"] == "missing" for v in strict):
            failures.append("fehlendes shared/memory.py wurde nicht gemeldet")

        # ... und eine fehlende Verdrahtung
        (root / "shared" / "memory.py").write_text(
            "def on_session_end(**kwargs):\n    pass\n", encoding="utf-8")
        (root / "__init__.py").write_text("# ohne Hook\n", encoding="utf-8")
        unwired = scan(root, check_memory_module=True)
        if not any(v["kind"] == "wiring" for v in unwired):
            failures.append("fehlende on_session_end-Verdrahtung wurde nicht gemeldet")

        # sauberer Baum muss leer sein
        with tempfile.TemporaryDirectory() as tmp2:
            clean = Path(tmp2)
            (clean / "shared").mkdir()
            (clean / "shared" / "memory.py").write_text(
                "def on_session_end(**kwargs):\n    pass\n", encoding="utf-8")
            (clean / "shared" / "scan.py").write_text("import re\n", encoding="utf-8")
            (clean / "__init__.py").write_text(
                "ctx.register_hook('on_session_end', memory_mod.on_session_end)\n",
                encoding="utf-8")
            rest = scan(clean, check_memory_module=True)
            if rest:
                failures.append(f"sauberer Baum meldet Verstoesse: {rest}")

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print("OK: Gate erkennt Code-, Dateinamen-, Instruktions- und Konfig-Verstoesse, "
          "akzeptiert Marker nur im Dateikopf, prueft die Verdrahtung und "
          "akzeptiert einen sauberen Baum")
    return 0


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "--check"
    if mode == "--selftest":
        return _selftest()
    if mode == "--check":
        violations = scan(ROOT, check_memory_module=True)
        if violations:
            print(json.dumps({"status": "failed", "count": len(violations),
                              "violations": violations}, ensure_ascii=False, indent=2))
            return 1
        print(json.dumps({"status": "ok", "count": 0, "root": str(ROOT)}))
        return 0
    print(f"unbekannter Modus: {mode}. Erlaubt: --check, --selftest", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
