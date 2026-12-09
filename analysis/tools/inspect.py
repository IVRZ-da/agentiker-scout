"""Inspect-Tool für mehrstufige Code-Analyse.

Extrahiert aus analysis_tools.py:
  - analysis_inspect_tool: Mehrstufige Code-Analyse (depth 1-5)
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict

from scout._fmt import fmt_err, fmt_ok

from ..tools.base import _try_create_plan_follow_plan
from .base import (
    _call_tool,
    _clear_symbol_line_cache,
    _degradation,
    _find_symbol_line,
    _persist_analysis,
    _summarize_diagnostics,
    _summarize_symbols,
    _validate_and_resolve_path,
)

logger = logging.getLogger("analysis")


def analysis_inspect_tool(args: dict, **kwargs) -> str:
    """Mehrstufige Code-Analyse.

    Führt depth-abhängig verschiedene code-intel Tools aus und
    aggregiert die Ergebnisse in einem strukturierten Report.
    """
    path = args.get("path", "")
    symbol = args.get("symbol", "")
    depth = min(args.get("depth", 2), 5)
    persist = args.get("persist", True)

    # Cache für die Analyse leeren (gilt nur für diesen Durchlauf)
    _clear_symbol_line_cache()

    # Path-Validierung
    path_error, resolved_path = _validate_and_resolve_path(path)
    if path_error:
        return fmt_err(f"{path_error} (path: {path})")
    path = resolved_path

    if not os.path.exists(path):
        return fmt_err(f"Path not found: {path}")

    report: Dict[str, Any] = {
        "tool": "analysis_inspect",
        "path": path,
        "symbol": symbol or None,
        "depth": depth,
        "layers": {},
        "summary": {},
    }

    # R11-09: ``code_symbols`` kennt nur eine Datei. Bei einem Verzeichnis wurde
    # bisher die erste Datei (__init__.py) inspiziert — 24 Symbole, keine
    # Rekursion, kein Hinweis. Jetzt werden die Quelldateien gesammelt und die
    # Symbole aggregiert; dateibezogene Layer entfallen sichtbar.
    is_dir = os.path.isdir(path)
    report["scope"] = "directory" if is_dir else "file"

    # Layer 1: Basis-Informationen (immer)
    if is_dir:
        files = _collect_source_files(path, limit=50)
        symbols, truncated = _symbols_for_directory(files, path)
        report["files_considered"] = len(files)
        report["layers"]["1_symbols"] = {
            "symbols": symbols,
            "count": len(symbols),
            "symbols_truncated": truncated,
            "files": [os.path.relpath(f, path) for f in files[:20]],
            "files_total": len(files),
        }
    else:
        try:
            sym_result = _call_tool("code_symbols", path=path, kind="all", max_results=200)
            layer1 = {"symbols": _summarize_symbols(sym_result), "count": 0}
            if isinstance(layer1["symbols"], list):
                layer1["count"] = len(layer1["symbols"])
            report["layers"]["1_symbols"] = layer1
        except Exception as e:
            report["layers"]["1_symbols"] = {"error": str(e)}

    if is_dir:
        # Dateibezogene Layer brauchen genau eine Datei. Sie werden nicht
        # stillschweigend auf eine beliebige Datei angewandt.
        report["layers"]["note"] = (
            "path ist ein Verzeichnis — Datei-Layer (diagnostics, overview, "
            "capsule, call hierarchy, deadcode, complexity) werden uebersprungen. "
            "Fuer diese Layer den Pfad einer Datei uebergeben."
        )
        report["summary"] = _build_summary(report["layers"])
        report["instruction"] = _build_report_instruction(report, path)
        if persist:
            _persist_analysis("analysis_inspect", args, report)
        return fmt_ok(report)

    if depth >= 1:
        try:
            diag_result = _call_tool("code_diagnostics", path=path)
            report["layers"]["2_diagnostics"] = _summarize_diagnostics(diag_result)
        except Exception as e:
            report["layers"]["2_diagnostics"] = {"error": str(e)}

    if depth >= 2:
        try:
            overview = _call_tool("code_overview", path=path, depth=1)
            report["layers"]["3_overview"] = overview if isinstance(overview, dict) else {"raw": overview}
        except Exception as e:
            report["layers"]["3_overview"] = {"error": str(e)}

        if symbol:
            report["layers"]["4_capsule"] = _build_capsule_layer(path, symbol)

    if depth >= 3:
        report["layers"]["5_call_hierarchy"] = _build_call_hierarchy_layer(path, symbol)

    if depth >= 4:
        report["layers"]["6_deadcode"] = _build_deadcode_layer(path)

    if depth >= 5:
        report["layers"]["7_complexity"] = _build_complexity_layer(path)
        # Layer 8-10: Nur bei depth=5 (volle Tiefe)
        try:
            report["layers"]["8_timeline"] = _build_timeline_layer(path, symbol)
        except Exception as e:
            report["layers"]["8_timeline"] = {"error": str(e)}
        try:
            report["layers"]["9_duplicates"] = _build_duplicates_layer(path)
        except Exception as e:
            report["layers"]["9_duplicates"] = {"error": str(e)}
        try:
            report["layers"]["10_dependency_risk"] = _build_dependency_risk_layer(path)
        except Exception as e:
            report["layers"]["10_dependency_risk"] = {"error": str(e)}

    report["summary"] = _build_summary(report["layers"])
    report["instruction"] = _build_report_instruction(report, path)

    if persist:
        _persist_analysis("analysis_inspect", args, report)

    # Optional: plan_follow Plan für tiefe Analysen
    if depth >= 4:
        _try_create_plan_follow_plan("analysis_inspect", path)

    # R16-05: ausgefallene Layer waren bisher unsichtbar — das Tool meldete "ok",
    # auch wenn kein einziger Layer Daten geliefert hatte.
    degraded = _degradation(report, report["layers"], len(report["layers"]),
                            "analysis_inspect")
    if degraded:
        return degraded
    return fmt_ok(report)


# ─── Helper: Capsule Layer ────────────────────────────────────────────


def _build_capsule_layer(path: str, symbol: str) -> dict:
    """Baut Layer 4: Symbol-Capsule mit Definition + Referenzen."""
    try:
        return {
            "definition": _call_tool("code_definition", path=path, symbol=symbol),
            "references_count": _call_tool("code_references", path=path, symbol=symbol, max_results=0),
        }
    except Exception as e:
        return {"error": str(e)}


# ─── Helper: Call Hierarchy Layer ─────────────────────────────────────


def _build_call_hierarchy_layer(path: str, symbol: str) -> dict:
    """Baut Layer 5: Call-Hierarchie."""
    try:
        if not symbol:
            return {"note": "symbol required for call hierarchy"}
        line = _find_symbol_line(path, symbol)
        if not line:
            return {"note": "symbol not found"}
        callees = _call_tool("code_callees", path=path, line=line)
        callers = _call_tool("code_callers", path=path, line=line)
        return {
            "callees": callees,
            "callers": callers,
        }
    except Exception as e:
        return {"error": str(e)}


# ─── Helper: Deadcode Layer ──────────────────────────────────────────


def _build_deadcode_layer(path: str) -> dict:
    """Baut Layer 6: Dead-Code-Analyse."""
    try:
        unused_imports = _call_tool("code_unused_finder", path=path, kinds=["imports"])
        unused_funcs = _call_tool("code_unused_finder", path=path, kinds=["functions"])
        return {
            "unused_imports": unused_imports,
            "unused_functions": unused_funcs,
        }
    except Exception as e:
        return {"error": str(e)}


# ─── Helper: Complexity Layer ──────────────────────────────────────────


def _build_complexity_layer(path: str) -> dict:
    """Baut Layer 7: Complexity-Analyse."""
    try:
        complexity = _call_tool("code_complexity", path=path, directory=True)
        metrics = _call_tool("code_metrics", path=path)
        return {
            "complexity": complexity,
            "metrics": metrics,
        }
    except Exception as e:
        return {"error": str(e)}


# ─── Helper: Timeline Layer (depth=5) ─────────────────────────────────


def _build_timeline_layer(path: str, symbol: str = "") -> dict:
    """Baut Layer 8: Code-Timeline (letzte Änderungen)."""
    result = {}
    try:
        diff = _call_tool("code_diff_analysis", path=path, base="HEAD~5", head="HEAD", max_files=5)
        if diff and isinstance(diff, dict):
            result["recent_changes"] = {
                "files": diff.get("changed_files", diff.get("summary", {}).get("changed_files", 0)),
                "insertions": diff.get("insertions", diff.get("summary", {}).get("insertions", 0)),
                "deletions": diff.get("deletions", diff.get("summary", {}).get("deletions", 0)),
            }
    except Exception as e:
        result["diff_error"] = str(e)
    if symbol:
        try:
            syms = _call_tool("code_symbols", path=path, pattern=symbol)
            line = 1
            if isinstance(syms, dict):
                for s in syms.get("symbols", []):
                    if s.get("name") == symbol:
                        line = s.get("line", 1)
                        break
            timeline = _call_tool("code_timeline", path=path, line=line, max_commits=5)
            if timeline:
                result["symbol_timeline"] = timeline
        except Exception as e:
            result["timeline_error"] = str(e)
    return result


# ─── Helper: Duplicates Layer (depth=5) ───────────────────────────────


def _build_duplicates_layer(path: str) -> dict:
    """Baut Layer 9: Duplikat-Erkennung."""
    try:
        dups = _call_tool("code_duplicates", path=path, min_lines=5, top_n=10)
        if isinstance(dups, dict):
            blocks = dups.get("duplicates", dups.get("data", []))
            return {"duplicate_count": len(blocks) if isinstance(blocks, list) else 0}
        return {"duplicate_count": 0}
    except Exception as e:
        return {"error": str(e)}


# ─── Helper: Dependency Risk Layer (depth=5) ──────────────────────────


def _build_dependency_risk_layer(path: str) -> dict:
    """Baut Layer 10: Dependency Risk Score."""
    try:
        risk = _call_tool("code_dependency_risk", path=path)
        if isinstance(risk, dict):
            return {
                "risk_score": risk.get("risk_score", risk.get("score", 0)),
                "risk_level": risk.get("risk_level", "unknown"),
            }
        return {"risk_score": 0}
    except Exception as e:
        return {"error": str(e)}


# ─── Helper: Summary ──────────────────────────────────────────────────


def _build_summary(layers: dict) -> dict:
    """Baut eine Zusammenfassung aus allen geladenen Layern."""
    summary = {}
    if "1_symbols" in layers and "count" in layers["1_symbols"]:
        summary["symbols"] = layers["1_symbols"]["count"]
    if "2_diagnostics" in layers:
        diag = layers["2_diagnostics"]
        summary["diagnostics"] = {
            "errors": diag.get("errors", 0),
            "warnings": diag.get("warnings", 0),
        }
    if "8_timeline" in layers:
        tl = layers["8_timeline"]
        if "recent_changes" in tl:
            summary["recent_changes"] = tl["recent_changes"]
    if "9_duplicates" in layers:
        dup = layers["9_duplicates"]
        if "duplicate_count" in dup:
            summary["duplicates"] = dup["duplicate_count"]
    if "10_dependency_risk" in layers:
        risk = layers["10_dependency_risk"]
        if "risk_score" in risk:
            summary["dependency_risk"] = risk["risk_score"]
    return summary


def _build_report_instruction(report: dict, path: str) -> str:
    """Baut die lesbare Instruction-Zeile aus dem Report."""
    s = report.get("summary", {})
    lines = [f"Analyse von {path} (Depth {report.get('depth', '?')})"]
    if "symbols" in s:
        lines.append(f"  {s['symbols']} Symbole gefunden")
    if "diagnostics" in s:
        d = s["diagnostics"]
        lines.append(f"  {d['errors']} Errors, {d['warnings']} Warnings")
    if report.get("scope") == "directory":
        lines.append(f"  Verzeichnis: {report.get('files_considered', 0)} Quelldateien, "
                     "Datei-Layer uebersprungen")
    return "\n".join(lines)


# ─── Verzeichnis-Inspect (R11-09) ────────────────────────────────────


_SOURCE_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rs"}
_SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv", "dist", "build",
    "site-packages", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox",
}


def _collect_source_files(root: str, limit: int = 50) -> list[str]:
    """Quelldateien unter ``root`` — sortiert, ohne Vendor-Verzeichnisse."""
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for name in sorted(filenames):
            if os.path.splitext(name)[1].lower() in _SOURCE_EXTS:
                files.append(os.path.join(dirpath, name))
                if len(files) >= limit:
                    return files
    return files


def _symbols_for_directory(
    files: list[str], root: str, max_symbols: int = 200,
) -> tuple[list[dict], bool]:
    """Symbole ueber mehrere Dateien sammeln, mit Herkunft und Cap."""
    symbols: list[dict] = []
    truncated = False
    for fpath in files:
        if len(symbols) >= max_symbols:
            truncated = True
            break
        try:
            result = _call_tool("code_symbols", path=fpath, kind="all", max_results=200)
        except Exception:  # noqa: BLE001 — eine kaputte Datei stoppt nicht den Rest
            continue
        syms = _summarize_symbols(result)
        if not isinstance(syms, list):
            continue
        rel = os.path.relpath(fpath, root)
        for sym in syms:
            symbols.append({**sym, "file": rel} if isinstance(sym, dict)
                           else {"name": str(sym), "file": rel})
            if len(symbols) >= max_symbols:
                truncated = True
                break
    return symbols, truncated
