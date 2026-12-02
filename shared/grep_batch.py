"""Ein grep fuer viele Patterns.

Der Scan-Runner startete bisher pro Pattern einen eigenen ``grep``-Prozess ueber
das gesamte Projekt — bei 32 grep-Patterns also 32 vollstaendige Dateibaum-
Durchlaeufe. Diese Datei gruppiert Patterns nach ihrem ``--include``-Glob, baut
eine Alternation und laesst grep **einmal pro Gruppe** laufen; die Zuordnung
Treffer→Pattern passiert danach in Python.

Damit gibt es genau eine grep-Implementierung, die sowohl BugHunt als auch die
Analysis-Pattern nutzen.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
from functools import lru_cache

from scout.shared.scan_paths import build_exclude_flags

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 60
#: Ab dieser Laenge wird die Alternation aufgeteilt (ARG_MAX und Lesbarkeit).
MAX_PATTERN_CHARS = 6000


def build_include_flags(file_glob: str) -> tuple[str, ...]:
    """Uebersetzt ``**/*.{ts,tsx}`` in grep-``--include``-Flags.

    ``--include`` matcht gegen den **Basisnamen**, nicht gegen den Pfad. Ein
    Glob mit Verzeichnisanteil (``**/admin/**/*.tsx``) ergab deshalb
    ``--include admin/*.tsx`` und traf nie eine Datei. Hier bleibt nur der
    Basisname; der Verzeichnisanteil wird nach dem Lauf per ``_glob_match``
    geprueft.
    """
    if not file_glob:
        return ()

    base = file_glob.replace("**/", "").rsplit("/", 1)[-1]
    if not base or base in ("*", "**"):
        return ()
    if "{" in base and "}" in base:
        prefix, rest = base.split("{", 1)
        extensions = rest.split("}", 1)[0].split(",")
        flags: list[str] = []
        for ext in extensions:
            ext = ext.strip()
            if ext:
                flags.extend(["--include", f"{prefix}{ext}"])
        return tuple(flags)

    return ("--include", base)


@lru_cache(maxsize=256)
def _glob_regex(glob: str) -> re.Pattern[str]:
    """Glob → Regex, mit gitignore-Semantik fuer Pfade.

    Ein Muster **ohne** ``/`` matcht gegen den Basisnamen auf jeder Ebene
    (``*.py`` trifft ``a.py`` und ``src/deep/a.py``), ein Muster **mit** ``/``
    ist relativ zur Wurzel verankert (``src/*.py`` trifft nur direkt in
    ``src/``). Ein fuehrender ``/`` verankert ebenfalls (``/a.py`` = nur oben).
    Das ist dieselbe Regel, die ``grep --include`` (Basename) und
    ``gitignore`` verwenden; vorher traf ``*.py`` nur die oberste Ebene,
    obwohl der Vorfilter rekursiv lieferte — die Treffer wurden nach dem Lauf
    verworfen.

    ``**`` matcht beliebig tief, ``*`` nur innerhalb eines Segments.
    """
    # "./a.py" ist (wie in gitignore) wurzelverankert, nicht "irgendwo".
    anchored = glob.startswith(("./", "/"))
    if glob.startswith("./"):
        glob = glob[2:]
    glob = glob.lstrip("/")
    anchored = anchored or "/" in glob

    out: list[str] = []
    i = 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif glob[i] == "*":
            out.append("[^/]*")
            i += 1
        elif glob[i] == "?":
            out.append("[^/]")
            i += 1
        elif glob[i] == "[":
            end = glob.find("]", i + 1)
            if end == -1:
                out.append(re.escape("["))
                i += 1
            else:
                body = glob[i + 1:end]
                # Ein "-" am Anfang/Ende ist literal; "!" negiert (fnmatch-Stil).
                negate = body.startswith("!")
                if negate:
                    body = body[1:]
                body = body.replace("\\", "\\\\")
                out.append("[" + ("^" if negate else "") + body + "]")
                i = end + 1
        elif glob[i] == "{":
            end = glob.find("}", i)
            if end == -1:
                out.append(re.escape(glob[i]))
                i += 1
            else:
                alternatives = glob[i + 1:end].split(",")
                out.append("(?:" + "|".join(re.escape(a.strip()) for a in alternatives) + ")")
                i = end + 1
        else:
            out.append(re.escape(glob[i]))
            i += 1
    prefix = "" if anchored else "(?:.*/)?"
    return re.compile("^" + prefix + "".join(out) + "$")


def _glob_match(path: str, root: str, glob: str) -> bool:
    """True, wenn ``path`` (relativ zu ``root``) dem Glob entspricht."""
    if not glob:
        return True
    try:
        rel = os.path.relpath(path, root)
    except ValueError:  # anderes Laufwerk
        rel = path
    rel = rel.replace(os.sep, "/")
    if rel.startswith("./"):
        rel = rel[2:]
    if rel == ".." or rel.startswith("../"):
        # Ausserhalb der Projektwurzel: ein Basename-Glob wuerde hier sonst
        # fremde Pfade akzeptieren.
        return False
    return _glob_regex(glob).match(rel) is not None


_GREP_LINE = re.compile(r"^(?P<file>.+?):(?P<line>\d+):(?P<content>.*)$")


def _parse_grep_line(line: str) -> dict | None:
    """``pfad:zeile:inhalt`` → dict.

    Regex statt ``split(":")``: Pfade duerfen Doppelpunkte enthalten, und der
    Inhalt auch — nur die erste ``:zahl:``-Folge trennt.

    ``_raw`` ist der ungekuerzte, ungestrippte Inhalt: gematcht wird gegen ihn
    (sonst gehen Treffer hinter Spalte 300 und Whitespace-Anker verloren),
    ausgeliefert wird nur ``match`` (gestrippt, 300 Zeichen).
    """
    match = _GREP_LINE.match(line)
    if match is None:
        return None
    content = match.group("content")
    return {
        "file": match.group("file"),
        "line": int(match.group("line")),
        "match": content.strip()[:300],
        "_raw": content,
    }


def _chunks(patterns: list[dict], limit: int = MAX_PATTERN_CHARS) -> list[list[dict]]:
    """Teilt Patterns so auf, dass die Alternation handhabbar bleibt."""
    groups: list[list[dict]] = []
    current: list[dict] = []
    size = 0
    for pattern in patterns:
        length = len(pattern["scan_query"]) + 5
        if current and size + length > limit:
            groups.append(current)
            current, size = [], 0
        current.append(pattern)
        size += length
    if current:
        groups.append(current)
    return groups


def _run_grep(cmd: list[str], timeout: int) -> tuple[list[str] | None, str]:
    """Fuehrt grep aus → ``(zeilen, grund)``.

    ``zeilen is None`` bedeutet: grep hat den Ausdruck abgelehnt (Syntaxfehler).
    ``grund`` ist ``""`` bei Erfolg, sonst ``"timeout"``/``"error"`` — C4/C5:
    vorher war ein Timeout von "keine Treffer" nicht zu unterscheiden.
    """
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        # C4: was grep bis zum Abbruch geschrieben hat, ist gueltig — verwerfen
        # hiess, bereits gefundene Treffer zu verlieren.
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        logger.warning("grep batch timeout nach %ds (%d Teiltreffer)",
                       timeout, len(partial.splitlines()))
        return partial.splitlines(), "timeout"
    except FileNotFoundError:
        logger.warning("grep nicht gefunden")
        return [], "error"
    except OSError as exc:
        logger.warning("grep batch fehlgeschlagen: %s", exc)
        return [], "error"

    if proc.returncode == 2:
        # C1: GNU grep kompiliert ALLE Muster, bevor es scannt — bei einem echten
        # Syntaxfehler ist stdout deshalb immer leer. Nicht-leeres stdout heisst
        # Datei-Fehler (unlesbar, verschwunden) und die Treffer bleiben gueltig.
        # Vorher wurde stdout verworfen und der -F-Fallback fand das Regex-Literal
        # nie: ein einziges unlesbares File loeschte alle Treffer des Laufs.
        if proc.stdout:
            logger.debug("grep rc=2 mit %d Treffern (Datei-Fehler): %s",
                         len(proc.stdout.splitlines()), (proc.stderr or "")[:200])
            return proc.stdout.splitlines(), ""
        # Echter Syntaxfehler: der Aufrufer muss einzeln nachfassen.
        logger.debug("grep Syntaxfehler: %s", (proc.stderr or "")[:200])
        return None, "syntax"
    if proc.returncode not in (0, 1):  # 1 = keine Treffer, kein Fehler
        logger.warning("grep exit %d: %s", proc.returncode, (proc.stderr or "")[:200])
        return [], "error"
    return proc.stdout.splitlines(), ""


def grep_batch(
    patterns: list[dict],
    project_root: str,
    timeout: int = DEFAULT_TIMEOUT,
    status: dict[str, str] | None = None,
) -> dict[str, list[dict]]:
    """Fuehrt alle grep-Patterns in moeglichst wenigen Subprozessen aus.

    Args:
        patterns: Dicts mit ``pattern_id`` und ``scan_query``, optional
            ``scan_file_glob``.
        project_root: Projektwurzel.
        timeout: Zeitlimit pro grep-Aufruf.

    Returns:
        ``{pattern_id: [{file, line, match}, ...]}`` — Patterns ohne Treffer
        fehlen im Ergebnis nicht zwangslaeufig, sie haben dann eine leere Liste.

    ``status`` (optional, out): ``pattern_id → "timeout"|"error"|"missing_path"``
    und ``"glob_rejected_all:<n>"``. Letzteres ist das Netz gegen stilles
    Nichts-Finden: grep hat ``n`` Zeilen geliefert, der Glob-Filter hat alle
    verworfen. Eine leere Liste ist damit eindeutig "nichts gefunden", nicht
    "durch den Filter gefallen".
    """
    results: dict[str, list[dict]] = {}
    usable: list[dict] = []
    compiled: dict[str, re.Pattern] = {}
    rejected: dict[str, int] = {}

    for pattern in patterns:
        pattern_id = pattern.get("pattern_id") or pattern.get("id") or ""
        query = pattern.get("scan_query") or ""
        if not pattern_id or not query:
            continue
        try:
            compiled[pattern_id] = re.compile(query)
        except re.error as exc:
            # Patterns sind grep-Regexe (BRE/ERE), nicht Python-Regexe: "eval(" ist
            # dort gueltig, hier nicht. Statt das Pattern zu verlieren, ordnen wir
            # Treffer ueber den Literal-Text zu.
            logger.debug("Pattern %s: kein Python-Regex (%s) — Literal-Fallback",
                         pattern_id, exc)
            compiled[pattern_id] = re.compile(re.escape(query))
        results.setdefault(pattern_id, [])
        usable.append({**pattern, "pattern_id": pattern_id})

    if not usable:
        return results

    # C5: ein nicht existierendes Ziel lieferte fuer jedes Pattern rc=2 und damit
    # "Keine Treffer" — der Scan meldete Sauberkeit fuer ein Verzeichnis, das
    # es nicht gibt.
    # C10: eine einzelne Datei ist ein gueltiges Ziel (grep liefert mit -H den Pfad).
    single_file = os.path.isfile(project_root)
    if not os.path.isdir(project_root) and not single_file:
        logger.warning("grep batch: Projektpfad existiert nicht: %s", project_root)
        for pattern in usable:
            if status is not None:
                status[pattern["pattern_id"]] = "missing_path"
        return results
    if not os.access(project_root, os.R_OK):
        # C5: chmod 000 lieferte rc=2 mit leerem stdout -> "Syntaxfehler" ->
        # "Keine Treffer". Ein unlesbares Verzeichnis ist ein Fehler, kein Befund.
        logger.warning("grep batch: Projektpfad nicht lesbar: %s", project_root)
        for pattern in usable:
            if status is not None:
                status[pattern["pattern_id"]] = "unreadable"
        return results

    # Gruppen: gleiche --include-Flags teilen sich einen grep-Lauf
    by_glob: dict[tuple[str, ...], list[dict]] = {}
    globs = {p["pattern_id"]: (p.get("scan_file_glob") or "") for p in usable}
    for pattern in usable:
        flags = build_include_flags(pattern.get("scan_file_glob", ""))
        # C12: kanonisch = Paare (Option, Wert) sortiert. `tuple(flags)` war es
        # nicht: "*.{ts,tsx}" und "*.{tsx,ts}" ergaben zwei Laeufe ueber denselben
        # Baum, und `sorted(flags)` zerlegte die Paare (Option/Wert).
        pairs = tuple(sorted(zip(flags[::2], flags[1::2]))) if flags else ()
        by_glob.setdefault(pairs, []).append(pattern)

    for pairs, group in by_glob.items():
        # Reihenfolge beim Kommando wieder herstellen.
        flags = tuple(item for pair in pairs for item in pair)
        for chunk in _chunks(group):
            # ``-E``: die Patterns sind als Regex geschrieben und werden auch
            # als Python-Regex zur Zuordnung kompiliert. Ohne -E nahm grep sie
            # als BRE, wo "(" und "|" literal sind — C009 und Verwandte trafen
            # dadurch nie. Muster, die ERE nicht kompiliert (z.B. "eval("),
            # laufen unten einzeln und notfalls als Fixed-String.
            cmd = ["grep", "-rnIEH", *flags, *build_exclude_flags()]
            for pattern in chunk:
                cmd.extend(["-e", pattern["scan_query"]])
            # "--" schuetzt vor Pfaden, die wie eine Option beginnen (C15).
            cmd.extend(["--", project_root])
            logger.debug("grep batch: %d Patterns", len(chunk))

            lines, reason = _run_grep(cmd, timeout)
            if reason in ("timeout", "error"):
                # C4: Timeout/Fehler ist kein "nichts gefunden" — nach oben melden.
                logger.debug("grep batch %s nach %ds (chunk %d)", reason, timeout, len(chunk))
                for pattern in chunk:
                    if status is not None:
                        status[pattern["pattern_id"]] = reason
                continue
            if lines is None:
                # Ein Pattern im Chunk ist fuer grep ungueltig: einzeln nachfassen,
                # damit die uebrigen nicht leer ausgehen.
                for pattern in chunk:
                    query = pattern["scan_query"]
                    single = ["grep", "-rnIEH", *flags, *build_exclude_flags(),
                              "-e", query, project_root]
                    single_lines, single_reason = _run_grep(single, timeout)
                    if single_reason in ("timeout", "error"):
                        if status is not None:
                            status[pattern["pattern_id"]] = single_reason
                        continue
                    if single_lines is None:
                        # ERE-Syntaxfehler (z.B. "eval("): als Fixed-String suchen
                        fixed = ["grep", "-rnIFH", *flags, *build_exclude_flags(),
                                 "-e", query, "--", project_root]
                        fixed_lines, fixed_reason = _run_grep(fixed, timeout)
                        if fixed_reason in ("timeout", "error"):
                            if status is not None:
                                status[pattern["pattern_id"]] = fixed_reason
                            continue
                        single_lines = fixed_lines or []
                    logger.debug("grep Einzellauf %s: %d Zeilen",
                                 pattern["pattern_id"], len(single_lines))
                    glob_root = os.path.dirname(project_root) or "." if single_file else project_root
                    _assign(single_lines, [pattern], compiled, results, globs, glob_root,
                            None if single_file else rejected)
                continue

            glob_root = os.path.dirname(project_root) or "." if single_file else project_root
            _assign(lines, chunk, compiled, results, globs, glob_root,
                    None if single_file else rejected)

    # Netz (0.6.20): grep hat Zeilen geliefert, der Glob-Filter hat alle
    # verworfen. Das ist kein "nichts gefunden", sondern ein Verdacht.
    if status is not None:
        for pid, n in rejected.items():
            if n and not results.get(pid):
                status.setdefault(pid, f"glob_rejected_all:{n}")

    return results


def _assign(
    lines: list[str],
    chunk: list[dict],
    compiled: dict[str, re.Pattern],
    results: dict[str, list[dict]],
    globs: dict[str, str] | None = None,
    project_root: str = "",
    rejected: dict[str, int] | None = None,
) -> None:
    """Ordnet grep-Ausgabezeilen den Patterns zu, die darauf passen.

    Geprueft wird nur der **Inhalt** der Zeile, nicht der Dateiname: ein
    Pattern, das zufaellig im Pfad steht, erzeugte sonst Falschtreffer.
    Zusaetzlich muss der Pfad zum ``scan_file_glob`` passen (Verzeichnisanteil).
    """
    globs = globs or {}
    for line in lines:
        parsed = _parse_grep_line(line)
        if parsed is None:
            continue
        raw = parsed.get("_raw", parsed["match"])
        for pattern in chunk:
            pid = pattern["pattern_id"]
            matcher = compiled[pid]
            # Gegen den vollen, ungestrippten Zeileninhalt matchen: Treffer
            # hinter Spalte 300 und Whitespace-Anker bleiben so erhalten.
            if not matcher.search(raw):
                continue
            if not _glob_match(parsed["file"], project_root, globs.get(pid, "")):
                # Bei einem Einzeldatei-Ziel ist der relpath nur der Basisname:
                # ein verankerter Glob ("src/*.py") kann dort strukturell nie
                # passen. Das ist ein Nutzungsfehler, kein Filterverdacht.
                if rejected is not None:
                    rejected[pid] = rejected.get(pid, 0) + 1
                continue
            # Eigenes dict je Pattern: kein gemeinsames Objekt, das ein
            # Aufrufer spaeter mutiert.
            results[pid].append({"file": parsed["file"], "line": parsed["line"],
                                 "match": parsed["match"]})
