"""graph_patterns.py — analysis_graph/pattern_discover Tool-Handler.

Extracted from analysis_tools.py (Phase C) for modularity.
Enthält Mermaid-Diagramm-Generierung und Pattern-Discovery-Tools.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict

from scout._fmt import fmt_err, fmt_ok

from .base import _validate_and_resolve_path, _validate_path

logger = logging.getLogger("analysis")


# ---------------------------------------------------------------------------
# Mermaid-Helper
# ---------------------------------------------------------------------------


_SAFE_NODE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_NODE_UNSAFE = re.compile(r"[^0-9A-Za-z_]+")


def _node_id(name: Any) -> str:
    """Mermaid-Knoten-ID: nur ``[A-Za-z0-9_]``.

    R9-08: ``a_-``/``b`` und ``a_- --> b`` entstanden, weil Pfade wie
    ``src/a.py`` unveraendert als Knotenname in den Graphen wanderten und
    Mermaid sie an ``.``/``/`` zerlegte. Die ID wird jetzt bereinigt, der
    Originalname steht als Label daneben.
    """
    text = _NODE_UNSAFE.sub("_", str(name).strip()).strip("_")
    return text or "n"


def _node_label(name: Any) -> str:
    return str(name).replace('"', "'")


def _edge_line(a: Any, b: Any) -> str:
    # Ein bereits sicherer Name bleibt blank (a --> b); nur Pfade/Sonderzeichen
    # bekommen eine bereinigte ID mit Original-Label.
    def side(name: Any) -> str:
        text = str(name)
        node = _node_id(text)
        return node if _SAFE_NODE.match(text) else f'{node}["{_node_label(text)}"]'

    return f"  {side(a)} --> {side(b)}"


def _existing_mermaid(data: Any) -> str | None:
    """Fertiges Mermaid durchreichen statt als Klartext neu zu parsen (R9-08).

    ``code_dependency_graph`` liefert ``mermaid`` bereits fertig. Der alte
    Code las den String als "a -> b"-Text und erzeugte kaputte Knoten.
    """
    if isinstance(data, str):
        text = data.strip()
        if not text:
            return None
        if text.startswith("```"):
            return text
        if text.startswith(("flowchart", "graph ", "graph(")):
            return f"```mermaid\n{text}\n```"
        return None
    if isinstance(data, dict):
        for key in ("mermaid", "mermaid_source", "graph"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return _existing_mermaid(value)
    return None


def _extract_edges(data: Any) -> list[tuple[Any, Any]]:
    """Kanten aus den realen code_intel-Formen lesen (R9-08).

    Unterstuetzt ``{"edges": [{"from","to"}]}``, ``{"edges": [[a,b]]}``,
    Listen von Paaren sowie das alte Textformat ``"a -> b"`` (Graph-of-Things).
    ``source``/``target`` und ``src``/``dst`` sind gleichwertig, weil die
    Tools beide Schreibweisen liefern.
    """
    edges: list[tuple[Any, Any]] = []

    if isinstance(data, str):
        for line in data.strip().split("\n"):
            if "->" not in line:
                continue
            parts = [part.strip() for part in line.split("->")]
            parts = [part for part in parts if part]
            if len(parts) >= 2:
                edges.append((parts[0].replace(" ", "_"), parts[-1].replace(" ", "_")))
        return edges

    raw = data
    if isinstance(data, dict):
        raw = data.get("edges") or data.get("dependencies") or []
        if not raw:
            # Altform: {"modules": [["a","b"]]} — Werte sind Paar-Listen.
            for value in data.values():
                if not isinstance(value, (list, tuple)):
                    continue
                for item in value:
                    if isinstance(item, (list, tuple)) and len(item) >= 2:
                        edges.append((item[0], item[-1]))
            return edges
    if not isinstance(raw, (list, tuple)):
        return edges
    for item in raw:
        if isinstance(item, dict):
            a = item.get("from", item.get("source", item.get("src")))
            b = item.get("to", item.get("target", item.get("dst")))
            if a is not None and b is not None:
                edges.append((a, b))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            edges.append((item[0], item[-1]))
    return edges


def _extract_loose_nodes(data: Any) -> list[Any]:
    """Einzelknoten ohne Kante — Altform ``{"modules": ["a", "b"]}``."""
    if not isinstance(data, dict):
        return []
    nodes: list[Any] = []
    for value in data.values():
        if not isinstance(value, (list, tuple)):
            continue
        for item in value:
            if isinstance(item, str):
                nodes.append(item)
    return nodes


def _extract_cycles(data: Any) -> list[list[Any]]:
    """Zyklen aus ``{"cycles": [{"cycle": [...]}]}`` und Listenformen (R9-08)."""
    cycles: list[list[Any]] = []
    raw = data
    if isinstance(data, dict):
        raw = data.get("cycles")
        if not isinstance(raw, list):
            raw = data.get("data")
    if not isinstance(raw, (list, tuple)):
        return cycles
    for item in raw:
        if isinstance(item, dict):
            nodes = item.get("cycle") or item.get("nodes") or []
            if isinstance(nodes, list) and len(nodes) >= 2:
                cycles.append(list(nodes))
                continue
            seq: list[Any] = []
            for edge in item.get("edges") or []:
                if isinstance(edge, dict):
                    a = edge.get("from", edge.get("source"))
                    b = edge.get("to", edge.get("target"))
                    if not seq and a is not None:
                        seq.append(a)
                    if b is not None:
                        seq.append(b)
            if len(seq) >= 2:
                cycles.append(seq)
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            cycles.append(list(item))
    return cycles


def _mermaid_from_dependency(data: Any) -> str:
    """Generiert einen Mermaid-Flowchart aus Dependency-Daten."""
    existing = _existing_mermaid(data)
    if existing:
        return existing

    edges = _extract_edges(data)
    nodes = _extract_loose_nodes(data)
    if not edges and not nodes:
        return "```mermaid\nflowchart LR\n  no_data[No dependency data to graph]\n```"
    lines = ["```mermaid", "flowchart LR"]
    lines.extend(f"  {_node_id(node)}" for node in nodes)
    lines.extend(_edge_line(a, b) for a, b in edges)
    lines.append("```")
    return "\n".join(lines)


def _mermaid_from_cycles(data: Any) -> str:
    """Generiert Mermaid-Diagramm aus Cycle-Daten."""
    existing = _existing_mermaid(data)
    if existing:
        return existing

    cycles = _extract_cycles(data)
    if not cycles:
        return "```mermaid\nflowchart LR\n  no_cycles[No cycles detected]\n```"

    lines = ["```mermaid", "flowchart LR"]
    for i, cycle in enumerate(cycles[:5]):
        lines.append(f"  subgraph C{i}[Cycle {i + 1}]")
        for node in cycle:
            lines.append(f'  {_node_id(node)}_{i}["{_node_label(node)}"]')
        for j in range(len(cycle) - 1):
            lines.append(f"  {_node_id(cycle[j])}_{i} --> {_node_id(cycle[j + 1])}_{i}")
        lines.append(f"  {_node_id(cycle[-1])}_{i} --> {_node_id(cycle[0])}_{i}")
        lines.append("  end")
        lines.append(f"  style C{i} fill:#ffcccc,stroke:#ff0000")
    lines.append("```")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# analysis_graph Tool
# ---------------------------------------------------------------------------


def _coerce_report(report: Any) -> tuple[dict | None, str]:
    """Normalisiert das ``report``-Argument zu einem Dict.

    Host-/Legacy-Pfade reichen den Report als JSON-String herein. Vorher
    stürzte ``report.get(...)`` dann mit AttributeError ab (D-12). Eine
    JSON-Liste wird auf den letzten Dict-Eintrag reduziert.
    """
    if isinstance(report, dict):
        return report, ""
    if isinstance(report, str):
        try:
            parsed = json.loads(report)
        except (json.JSONDecodeError, TypeError) as e:
            return None, f"report ist kein gueltiges JSON: {e}"
        return _coerce_report(parsed)
    if isinstance(report, (list, tuple)):
        for item in reversed(report):
            if isinstance(item, dict):
                return item, ""
        return None, "report enthaelt kein Objekt"
    return None, (
        f"report muss ein Objekt oder JSON-String sein "
        f"(erhalten: {type(report).__name__})"
    )


def analysis_graph_tool(args: dict, **kwargs) -> str:
    """Generiert ein Mermaid-Diagramm aus Analyse-Ergebnissen."""
    report = args.get("report", {})
    graph_type = args.get("type", "dependency")

    if not report:
        return fmt_err("report is required")

    coerced, report_error = _coerce_report(report)
    if coerced is None:
        return fmt_err(report_error or "report muss ein Objekt sein")
    report = coerced

    result: Dict[str, Any] = {
        "tool": "analysis_graph",
        "type": graph_type,
        "report_tool": report.get("tool", "unknown"),
        "graph": "",
    }

    # Beste Daten aus dem Report extrahieren
    sections = report.get("sections", report.get("layers", report.get("findings", report)))
    if not isinstance(sections, dict):
        sections = report
    graphs = sections.get("4_graphs")
    if not isinstance(graphs, dict):
        graphs = {}

    if graph_type == "dependency":
        dep_data = (
            sections.get("dependency_graph") or
            graphs.get("dependency_graph") or
            report.get("dependency_graph") or
            {}
        )
        # R9-08: ``code_dependency_graph`` liefert die Kanten direkt im
        # Ergebnis (``edges``/``mermaid``), nicht unter ``dependency_graph``.
        # Ohne diesen Zweig blieb jeder echte Graph ungezeichnet.
        if not dep_data and any(k in report for k in ("edges", "mermaid", "dependencies")):
            dep_data = report
        result["graph"] = _mermaid_from_dependency(dep_data)
        result["note"] = "Mermaid flowchart of module dependencies."

    elif graph_type == "cycles":
        cycle_data = (
            sections.get("cycles") or
            graphs.get("cycles") or
            report.get("cycles") or
            {}
        )
        result["graph"] = _mermaid_from_cycles(cycle_data)
        result["note"] = "Mermaid diagram showing circular dependencies."

    elif graph_type == "summary":
        summary = report.get("summary", {})
        lines = ["```mermaid", "flowchart LR"]
        for key, value in summary.items():
            if isinstance(value, (int, float, str)):
                lines.append(f"  {key}({key}: {value})")
        lines.append("```")
        result["graph"] = "\n".join(lines)
        result["note"] = "Mermaid overview of analysis summary."

    return fmt_ok(result)


# ---------------------------------------------------------------------------
# analysis_pattern_discover Tool (P4)
# ---------------------------------------------------------------------------


def analysis_pattern_discover_tool(args: dict, **kwargs) -> str:
    """Discover unregistered code patterns that look like bugs."""
    from scout._fmt import fmt_err, fmt_ok

    path = args.get("path", "")
    scan_language = args.get("scan_language", "")
    min_frequency = args.get("min_frequency", 3)
    frameworks_opt = args.get("frameworks", [])

    error = _validate_path(path)
    if error:
        return fmt_err(error)

    path_error, resolved_path = _validate_and_resolve_path(path, require_exists=True)
    # R15-35: kein pragma — der Zweig laeuft bei relativem, nicht
    # existierendem Pfad regulaer (Path not found).
    if path_error:
        return fmt_err(f"{path_error} (path: {path})")
    path = resolved_path

    report: Dict[str, Any] = {
        "path": path,
        "candidates": [],
        "summary": {"patterns_scanned": 0, "patterns_found": 0, "gaps_found": 0},
    }

    # ── Framework Auto-Detection ───────────────────────────────────
    fw_names: list[str] = []
    if not frameworks_opt:
        try:
            from scout.shared.framework_detector import FrameworkDetector
            detector = FrameworkDetector(path)
            fw_profile = detector.detect_fast()
            fw_names = []
            for fw_list in fw_profile.frameworks.values():
                for fw in fw_list:
                    fw_names.append(fw.name)
            report["frameworks"] = {
                cat: [fw.name for fw in fws]
                for cat, fws in fw_profile.frameworks.items()
            }
        except Exception as e:
            logger.debug("framework detection failed: %s", e)
    else:
        fw_names = list(frameworks_opt)
        # frameworks als Liste übergeben
        report["frameworks"] = {"specified": fw_names}

    # scan_language aus Framework ableiten wenn nicht explizit
    if not scan_language and fw_names:
        lang_map = {
            "typescript": ["typescript"],
            "javascript": ["javascript"],
            "go": ["go", "go-chi", "go-fiber"],
            "rust": ["rust"],
            "python": ["python", "fastapi", "django"],
        }
        for lang, fw_group in lang_map.items():
            if any(fw in fw_names for fw in fw_group):
                scan_language = lang
                break

    try:
        # 1. Vorhandene Shared Patterns laden (optional Framework-gefiltert)
        from scout.shared.patterns import get_patterns_for_analysis, get_patterns_for_frameworks

        if fw_names and report.get("frameworks"):
            # Framework-gefilterte Patterns laden
            existing = get_patterns_for_frameworks(
                report["frameworks"], scan_language
            )
            report["frameworks_used_for_filter"] = True
        else:
            existing = get_patterns_for_analysis(scan_language)
        existing_queries = set()
        for p in existing:
            query = p.get("scan_query", "")
            if query:
                existing_queries.add(query.lower())

        report["summary"]["patterns_scanned"] = len(existing)

        # 2. Statistische Analyse: Häufige Code-Muster erkennen
        candidates = []

        # 2a. Python: try/except Blöcke ohne passende Patterns
        if not scan_language or scan_language == "python":
            _discover_python_patterns(path, candidates, existing_queries, min_frequency)

        # 2b. TypeScript/JavaScript: Häufige Debug/Logging Muster
        if not scan_language or scan_language in ("typescript", "javascript"):
            _discover_ts_patterns(path, candidates, existing_queries, min_frequency)

        # 2c. Go: Häufige Fehlerbehandlungs-Muster
        if not scan_language or scan_language == "go":
            _discover_go_patterns(path, candidates, existing_queries, min_frequency)

        # 3. Confidence-Scores berechnen und sortieren
        for c in candidates:
            score = 0.5
            # Höhere Frequenz = höhere Confidence
            if c.get("frequency", 0) > 10:
                score += 0.3
            elif c.get("frequency", 0) > 5:
                score += 0.15
            # Mit Beschreibung = höhere Confidence
            if c.get("description"):
                score += 0.1
            # Fix-Vorschlag = höhere Confidence
            if c.get("suggested_fix"):
                score += 0.1
            c["confidence"] = round(min(score, 1.0), 2)

        candidates.sort(key=lambda c: c.get("confidence", 0), reverse=True)

        # 4. Limit auf Top-10
        report["candidates"] = candidates[:10]
        report["summary"]["gaps_found"] = len(candidates)
        report["summary"]["patterns_found"] = len(
            [c for c in candidates if c.get("confidence", 0) > 0.6]
        )

        # 5. Auto-save: hochkonfidente Candidates ins Shared Repository
        saved_count = 0
        for c in candidates[:10]:
            if c.get("confidence", 0) > 0.6:
                try:
                    from scout.shared.patterns import save_pattern
                    save_pattern({
                        "name": c.get("suggested_name", ""),
                        "category": c.get("category", ""),
                        "severity": c.get("severity", "P2"),
                        "description": c.get("description", ""),
                        "scan_type": c.get("scan_type", "grep"),
                        "scan_query": c.get("scan_query", ""),
                        "scan_file_glob": c.get("scan_file_glob", ""),
                        "scan_language": c.get("scan_language", ""),
                        "fix_description": c.get("suggested_fix", ""),
                        "analysis_kinds": [c.get("category", "code-quality")],
                        "auto_analysis": True,
                        "source_plugin": "analysis",
                    })
                    saved_count += 1
                except Exception as e:
                    logger.debug("pattern auto-save failed for %s: %s",
                                 c.get("suggested_name", "?"), e)
        report["summary"]["auto_saved"] = saved_count

    except Exception as e:
        logger.warning("pattern discovery error: %s", e)
        report["summary"]["error"] = str(e)

    return fmt_ok(report)


# ---------------------------------------------------------------------------
# Pattern Discovery Helfer
# ---------------------------------------------------------------------------


def _discover_python_patterns(
    path: str,
    candidates: list,
    existing_queries: set,
    min_frequency: int,
) -> None:
    """Findet ungedeckte Python-spezifische Patterns."""
    import subprocess

    # Silent catch (except: pass) — prüfen ob schon gedeckt
    q1 = "except.*?:\\s*pass"
    if q1 not in existing_queries:
        try:
            r = subprocess.run(
                ["grep", "-rn", "-e", q1, path, "--include=*.py"],
                capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0:
                count = len(r.stdout.strip().split("\n"))
                if count >= min_frequency:
                    candidates.append({
                        "suggested_name": "Silent Catch (Python)",
                        "category": "code-quality",
                        "severity": "P2",
                        "scan_type": "grep",
                        "scan_query": q1,
                        "scan_file_glob": "**/*.py",
                        "scan_language": "python",
                        "frequency": count,
                        "description": "Leeres except: pass ohne Logging. Fehler werden verschluckt.",
                        "suggested_fix": "Im except-Block mindestens logger.warning() verwenden.",
                    })
        except Exception as e:
            logger.debug("silent catch (except: pass) pattern discovery failed: %s", e)

    # Mutable Default Args
    q2 = r"def \\w+\\([^)]*=\\{\\s*\\}|def \\w+\\([^)]*=\\[\\s*\\]"
    if q2 not in existing_queries:
        try:
            r = subprocess.run(
                ["grep", "-rn", "-E", "-e", q2, path, "--include=*.py"],
                capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0:
                count = len(r.stdout.strip().split("\n"))
                if count >= min_frequency:
                    candidates.append({
                        "suggested_name": "Mutable Default Arguments",
                        "category": "code-quality",
                        "severity": "P2",
                        "scan_type": "grep",
                        "scan_query": q2,
                        "scan_file_glob": "**/*.py",
                        "scan_language": "python",
                        "frequency": count,
                        "description": "Mutable Default Args (list/dict) werden zwischen Aufrufen geteilt.",
                        "suggested_fix": "Default auf None setzen und im Body initialisieren.",
                    })
        except Exception as e:
            logger.debug("mutable default args pattern discovery failed: %s", e)


def _discover_ts_patterns(
    path: str,
    candidates: list,
    existing_queries: set,
    min_frequency: int,
) -> None:
    """Findet ungedeckte TypeScript/JavaScript Patterns."""
    import subprocess
    ts_glob = "--include=*.ts"
    tsx_glob = "--include=*.tsx"

    # console.log ohne passende Patterns prüfen
    q1 = r"console\.(log|warn|error)\("
    if q1 not in existing_queries:
        try:
            r = subprocess.run(
                ["grep", "-rn", "-E", "-e", q1, path, ts_glob, tsx_glob, "--include=*.js", "--include=*.jsx"],
                capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0:
                count = len(r.stdout.strip().split("\n"))
                if count >= min_frequency:
                    candidates.append({
                        "suggested_name": "Console Log",
                        "category": "code-quality",
                        "severity": "P3",
                        "scan_type": "grep",
                        "scan_query": q1,
                        "scan_file_glob": "**/*.{ts,tsx,js,jsx}",
                        "scan_language": "typescript",
                        "frequency": count,
                        "description": "console.log/warn/error in Produktionscode — Debug-Überreste.",
                        "suggested_fix": "Durch logger.debug() ersetzen oder entfernen.",
                    })
        except Exception as e:
            logger.debug("console.log pattern discovery failed: %s", e)

    # any statt unknown
    q2 = r":\s*any\b"
    if q2 not in existing_queries:
        try:
            r = subprocess.run(
                ["grep", "-rn", "-E", "-e", q2, path, ts_glob, tsx_glob],
                capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0:
                count = len(r.stdout.strip().split("\n"))
                if count >= min_frequency:
                    candidates.append({
                        "suggested_name": "TypeScript 'any' statt 'unknown'",
                        "category": "typescript",
                        "severity": "P3",
                        "scan_type": "grep",
                        "scan_query": q2,
                        "scan_file_glob": "**/*.{ts,tsx}",
                        "scan_language": "typescript",
                        "frequency": count,
                        "description": ": any deaktiviert Type Checking. unknown ist type-safe.",
                        "suggested_fix": ": any durch : unknown ersetzen und Typ-Guards nutzen.",
                    })
        except Exception as e:
            logger.debug("any-vs-unknown pattern discovery failed: %s", e)

    # force-dynamic in Next.js
    q3 = r"export\s+(const\s+)?dynamic\s*=\s*['\"]force"
    if q3 not in existing_queries:
        try:
            r = subprocess.run(
                ["grep", "-rn", "-E", "-e", q3, path, ts_glob, tsx_glob],
                capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0:
                count = len(r.stdout.strip().split("\n"))
                if count >= min_frequency:
                    candidates.append({
                        "suggested_name": "force-dynamic Export",
                        "category": "code-quality",
                        "severity": "P3",
                        "scan_type": "grep",
                        "scan_query": q3,
                        "scan_file_glob": "**/*.{ts,tsx}",
                        "scan_language": "typescript",
                        "frequency": count,
                        "description": "force-dynamic deaktiviert Caching. Nur nutzen wenn nötig.",
                        "suggested_fix": "Auf 'auto' setzen oder Route Segment Config prüfen.",
                    })
        except Exception as e:
            logger.debug("force-dynamic pattern discovery failed: %s", e)


def _discover_go_patterns(
    path: str,
    candidates: list,
    existing_queries: set,
    min_frequency: int,
) -> None:
    """Findet ungedeckte Go Patterns."""
    import subprocess

    q1 = r"if err\s*!=\s*nil\s*\{\s*$"
    if q1 not in existing_queries:
        try:
            r = subprocess.run(
                ["grep", "-rn", "-E", "-e", q1, path, "--include=*.go"],
                capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0:
                count = len(r.stdout.strip().split("\n"))
                if count >= min_frequency:
                    candidates.append({
                        "suggested_name": "Error ohne Handling",
                        "category": "code-quality",
                        "severity": "P2",
                        "scan_type": "grep",
                        "scan_query": q1,
                        "scan_file_glob": "**/*.go",
                        "scan_language": "go",
                        "frequency": count,
                        "description": "if err != nil { } — Error wird ignoriert (leerer Block).",
                        "suggested_fix": "Error immer loggen oder returned werden.",
                    })
        except Exception as e:
            logger.debug("go error handling pattern discovery failed: %s", e)
