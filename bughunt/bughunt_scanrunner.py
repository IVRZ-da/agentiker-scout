"""Scan-Runner für bug_hunt_scan() — automatische Ausführung von grep, regex + code_intel Scans.

Architektur:
- **grep-Scans** (security, code-quality pattern mit scan_type=grep) → automatisch via subprocess
- **regex-Scans** (scan_type=regex) → Python-``re`` über denselben Dateibaum (kein BRE-Limit)
- **code_intel-Scans** (Custom-Patterns mit scan_type=code_security_scan & Co.) → via Registry
  Dispatch, Namespace-first (``code_review``/``op=security_scan``), Legacy-Fallback
- **code_search** / **code_diagnostics** → weiterhin Instructions (kein auto-exec)

Alle Wege teilen dieselben Verzeichnisausschlüsse (``shared/scan_paths``): kein
Treffer aus ``node_modules``, ``dist`` oder ``.venv``.
"""
import logging
import re
import subprocess
from typing import Optional

from scout.shared.grep_batch import grep_batch
from scout.shared.regex_scan import regex_batch
from scout.shared.scan_paths import build_exclude_flags

logger = logging.getLogger(__name__)

#: ANSI-Escapes aus Rich-Ausgaben entfernen, bevor Text geprüft wird.
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

# ASCII-freundliche Severity-Icons
SEVERITY_ICONS = {"P0": "[P0]", "P1": "[P1]", "P2": "[P2]", "P3": "[P3]", "INFO": "[INFO]"}


def run_grep_scan(scan_query: str, scan_file_glob: str,
                  project_root: str, timeout: int = 30) -> list[dict]:
    """Execute a grep scan and return structured matches.

    Args:
        scan_query: Regex pattern to search for.
        scan_file_glob: Glob pattern for files to include (e.g. '**/*.ts').
        project_root: Absolute path to the project root.
        timeout: Max seconds for grep to run.

    Returns:
        List of dicts with keys: file, line, match, context
    """
    results = []
    try:
        # Build --include flags from glob pattern
        include_flag = []
        if scan_file_glob:
            # Handle patterns like **/*.ts → *.ts für grep --include
            # or **/*.{ts,tsx} → separate includes
            pattern = scan_file_glob.replace("**/", "")
            if "{" in pattern and "}" in pattern:
                # Multiple extensions: {ts,tsx} → --include=*.ts --include=*.tsx
                parts = pattern.split("{", 1)
                prefix = parts[0]
                extensions = parts[1].split("}", 1)[0].split(",")
                for ext in extensions:
                    include_flag.extend(["--include", f"{prefix}{ext}"])
            else:
                include_flag = ["--include", pattern]

        # Review #157391 (Empfehlung): "-e <muster>" + "--" vor dem Pfad, damit ein
        # gespeichertes Pattern, das mit "-" beginnt, nicht als grep-Option gilt.
        cmd = ["grep", "-rnI", *include_flag, *build_exclude_flags(),
               "-e", scan_query, "--", project_root]
        logger.debug("Scan-Runner: %s", " ".join(str(c) for c in cmd))

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        if proc.returncode == 0 or proc.returncode == 1:
            # 0 = matches found, 1 = no matches (not an error)
            for line in proc.stdout.splitlines():
                match = _parse_grep_line(line)
                if match:
                    results.append(match)
        else:
            logger.warning("grep exit code %d: %s", proc.returncode,
                           proc.stderr[:200] if proc.stderr else "")

    except subprocess.TimeoutExpired:
        logger.warning("grep scan timed out after %ds: %s", timeout, scan_query[:50])
    except FileNotFoundError:
        logger.warning("grep not found on system")
    except Exception as e:
        logger.warning("grep scan failed: %s", e)

    return results


# ---------------------------------------------------------------------------
# code_intel Scan Dispatch (Phase 1 — Neue Scan-Typen)
# ---------------------------------------------------------------------------
# 🔴 F2: Graceful Degradation — jeder Scan hat try/except
# Wenn code_intel Plugin nicht geladen ist, wird der Scan übersprungen
# und als "not available" vermerkt (kein Abbruch des gesamten Batches).

# Mapping: scan_type → registry tool name
#
# code_intel 0.6.25 hat seine 70 Einzeltools zu 7 Namespace-Dispatchern gefaltet:
# ``code_security_scan`` heißt jetzt ``code_review`` mit ``op="security_scan"``.
# Die alten Namen sind mit ``CODE_INTEL_NAMESPACES=0`` noch da, deshalb steht
# ``legacy`` daneben: der Scan nimmt den Namespace, wenn er registriert ist, und
# fällt sonst auf den Einzelnamen zurück.
_CODE_INTEL_SCAN_MAP = {
    "code_security_scan": {
        "tool": "code_review",
        "op": "security_scan",
        "legacy": "code_security_scan",
        "kwargs": {"severity": "all"},
        "finding_extractor": lambda r: [
            {"file": f.get("file", ""), "line": f.get("line", 0),
             "evidence": f.get("evidence", f.get("description", ""))[:200],
             "severity": _map_security_severity(f.get("severity", "P3"))}
            for f in (r.get("findings", []) if isinstance(r, dict) else [])
        ],
    },
    "code_search_by_error": {
        "tool": "code_search",
        "op": "search_by_error",
        "legacy": "code_search_by_error",
        "kwargs": {},
        "finding_extractor": lambda r: [
            {"file": e.get("file", ""), "line": e.get("line", 0),
             "evidence": e.get("evidence", e.get("match", ""))[:200],
             "severity": "P2"}
            for e in (r.get("errors", r.get("data", [])) if isinstance(r, dict) else [])
        ],
    },
    "code_diagnostics": {
        "tool": "code_lsp",
        "op": "diagnostics",
        "legacy": "code_diagnostics",
        "kwargs": {},
        "finding_extractor": lambda r: [
            {"file": d.get("file", d.get("path", "")), "line": d.get("line", d.get("range", {}).get("start", {}).get("line", 0) if isinstance(d.get("range"), dict) else 0),
             "evidence": d.get("message", d.get("text", ""))[:200],
             "severity": _map_security_severity(d.get("severity", "P3"))}
            for d in (r.get("diagnostics", r.get("data", [])) if isinstance(r, dict) else [])
        ],
    },
    "code_todo_finder": {
        "tool": "code_search",
        "op": "todo_finder",
        "legacy": "code_todo_finder",
        "kwargs": {},
        "finding_extractor": lambda r: [
            {"file": m.get("file", ""), "line": m.get("line", 0),
             "evidence": m.get("match", m.get("content", ""))[:200],
             "severity": "P3"}
            for m in (r.get("matches", r.get("data", [])) if isinstance(r, dict) else [])
        ],
    },
    "console_errors": {
        "tool": "mcp_chrome_devtools_list_console_messages",
        "kwargs": {},
        "finding_extractor": lambda r: _extract_console_errors(r),
    },
    # Struktur-Scans: lieferten vorher als scan_type="code_search" eine
    # grep-Suche nach dem Tool-Namen selbst (C021/C024) — also nie einen Fund.
    "code_duplicates": {
        "tool": "code_review",
        "op": "duplicates",
        "legacy": "code_duplicates",
        "kwargs": {"min_lines": 6, "top_n": 20},
        "finding_extractor": lambda r: [
            {
                "file": (g.get("functions") or [{}])[0].get("file", ""),
                "line": (g.get("functions") or [{}])[0].get("line", 0),
                "evidence": " == ".join(
                    f"{f.get('name')} ({f.get('file')}:{f.get('line')})"
                    for f in g.get("functions", [])
                )[:200],
                "severity": "P3",
            }
            for g in (r.get("duplicates", []) if isinstance(r, dict) else [])
        ],
    },
    "code_unused_finder": {
        "tool": "code_review",
        "op": "unused_finder",
        "legacy": "code_unused_finder",
        "kwargs": {"kinds": ["imports"]},
        "finding_extractor": lambda r: [
            {
                "file": u.get("file", f.get("file", "")),
                "line": u.get("line", 0),
                "evidence": (u.get("statement") or u.get("name") or "")[:200],
                "severity": "P3",
            }
            for f in (r.get("files", []) if isinstance(r, dict) else [])
            for u in f.get("unused", [])
        ],
    },
    "network_errors": {
        "tool": "mcp_chrome_devtools_list_network_requests",
        "kwargs": {},
        "finding_extractor": lambda r: _extract_network_errors(r),
    },
}


def is_mcp_devtools_available() -> bool:
    """Prüft ob Chrome DevTools MCP Tools in der Hermes Registry verfügbar sind.

    Returns:
        True wenn mcp_chrome_devtools Tools registriert sind.
    """
    try:
        from scout.shared.registry import registry
        return registry.get_entry("mcp_chrome_devtools_list_console_messages") is not None
    except (ImportError, AttributeError):
        return False


def _extract_console_errors(result) -> list[dict]:
    """Extrahiert Console Error/Warning Findings aus list_console_messages Ergebnis.

    Erwartet Ergebnis von mcp_chrome_devtools_list_console_messages():
    {"result": "## Console messages\\n<Message level=error ...>\\n..."}
    oder strukturiertes Format.

    Returns:
        Liste von Finding-Dicts (leer wenn keine Fehler).
    """
    if not result:
        return []
    findings = []
    # Textuelles Format parsen (Fallback)
    if isinstance(result, str):
        for line in result.split("\n"):
            if any(level in line.lower() for level in ("error", "warning", "warn")):
                findings.append({
                    "file": "browser_console",
                    "line": 0,
                    "evidence": line[:200],
                    "severity": "P1" if "error" in line.lower() else "P2",
                })
    elif isinstance(result, dict):
        # Strukturiertes Format (JSON-Response)
        raw = _get_result_text(result)
        if raw:
            for line in raw.split("\n"):
                if any(level in line.lower() for level in ("error", "warning", "warn")):
                    findings.append({
                        "file": "browser_console",
                        "line": 0,
                        "evidence": line[:200],
                        "severity": "P1" if "error" in line.lower() else "P2",
                    })
    return findings


def _get_result_text(result: dict) -> str:
    """Hilfsfunktion: Extrahiert Text aus verschiedenen MCP-Response-Formaten."""
    if not isinstance(result, dict):
        return ""
    # MCP-Format: result["result"]["content"][...]["text"]
    res = result.get("result", result)
    if isinstance(res, dict):
        content = res.get("content")
        if isinstance(content, list):
            texts = []
            for c in content:
                if isinstance(c, dict):
                    texts.append(c.get("text", ""))
            return "\n".join(t for t in texts if t)
        text = res.get("text", "")
        if text:
            return text
    # Roh-Format: result["result"] ist String
    if isinstance(res, str):
        return res
    return ""


def _extract_network_errors(result) -> list[dict]:
    """Extrahiert 4xx/5xx Network Findings aus list_network_requests Ergebnis.

    Erwartet Ergebnis von mcp_chrome_devtools_list_network_requests().
    Parst textuelles Format mit Status-Codes.
    """
    if not result:
        return []
    findings = []
    raw = result if isinstance(result, str) else _get_result_text(result or {})
    if not raw:
        return []
    for line in raw.split("\n"):
        # Format: reqid=N METHOD URL [STATUS]
        match = re.search(r"\[(\d{3})\]", line)
        if match:
            status = int(match.group(1))
            if status >= 400:
                severity = "P1" if status >= 500 else "P2"
                findings.append({
                    "file": "browser_network",
                    "line": 0,
                    "evidence": line.strip()[:200],
                    "severity": severity,
                })
    return findings


def _map_security_severity(sev: str) -> str:
    """Map security scan severity to P-Level."""
    sev_map = {"CRITICAL": "P0", "HIGH": "P1", "MEDIUM": "P2", "LOW": "P3", "INFO": "INFO"}
    return sev_map.get(sev.upper(), "P2")


def _run_code_intel_scan(scan_type: str, scan_path: str) -> dict:
    """Führt einen code-intel Scan via Registry Dispatch aus.

    code_intel 0.6.25 registriert standardmäßig nur noch die 7
    Namespace-Dispatcher (``code_review`` mit ``op="security_scan"``). Der
    Legacy-Einzelname existiert nur mit ``CODE_INTEL_NAMESPACES=0`` — deshalb
    erst den Namespace versuchen, dann den alten Namen.

    🔴 F2: Bei fehlendem Plugin/Registry → graceful Fallback.
    Returns: dict mit "findings" (list) und "tool_status".
    """
    scan_config = _CODE_INTEL_SCAN_MAP.get(scan_type)
    if not scan_config:
        return {"findings": [], "tool_status": "unknown_scan_type"}

    kwargs = dict(scan_config["kwargs"])
    kwargs["path"] = scan_path
    # code_intel ab 0.6.42 liefert JSON als Default; explizit setzen, damit ein
    # spaeterer Default-Wechsel die Scans nicht wieder in Panel-Text kippt.
    kwargs.setdefault("format", "json")
    op = scan_config.get("op")
    if op:
        kwargs["op"] = op

    try:
        from scout.shared.registry import registry
    except (ImportError, AttributeError) as exc:
        return {"findings": [], "tool_status": f"registry nicht verfügbar: {exc}"}

    candidates = [scan_config["tool"]]
    legacy = scan_config.get("legacy")
    if legacy and legacy not in candidates:
        candidates.append(legacy)

    entry = None
    tool_name = candidates[0]
    for name in candidates:
        entry = registry.get_entry(name)
        if entry is not None:
            tool_name = name
            break
    if entry is None:
        logger.debug("code_intel scan skipped — %s not registered", " / ".join(candidates))
        hint = f"{scan_config['tool']} (op={op})" if op else scan_config["tool"]
        return {"findings": [], "tool_status": f"{hint} nicht verfügbar (Plugin?)"}

    try:
        # Handle both handler signatures:
        # (args: dict, **kwargs) — standard Hermes pattern
        # (**kwargs) — some tools only accept keyword args
        try:
            result = entry.handler(kwargs)
        except TypeError:
            result = entry.handler(**kwargs)
        if isinstance(result, str):
            import json
            try:
                result = json.loads(result)
            except (json.JSONDecodeError, TypeError):
                # code_intel rendert Panels (Rich) — nicht als JSON parsebar.
                # "keine Funde" lässt sich trotzdem sicher erkennen, alles andere
                # muss der Agent selbst nachsehen.
                plain = _ANSI.sub("", result)
                if "No Vulnerabilities Found" in plain:
                    return {"findings": [], "tool_status": "ok", "raw_count": 0}
                hint = f"{scan_config['tool']} (op={op})" if op else tool_name
                return {
                    "findings": [],
                    "tool_status": f"{hint}: Ergebnis ist Rich-Text, nicht JSON — bitte diesen Aufruf direkt ausführen",
                }

        extractor = scan_config["finding_extractor"]
        findings = extractor(result) if callable(extractor) else []
        return {"findings": findings, "tool_status": "ok", "raw_count": len(findings)}

    except Exception as e:
        # 🔴 F2: Graceful Degradation — kein Abbruch
        logger.debug("code_intel scan %s failed: %s", tool_name, e)
        return {"findings": [], "tool_status": f"{tool_name}: {e}"}


def _parse_grep_line(line: str) -> Optional[dict]:
    """Parse a single grep output line into a structured result.

    Format: filepath:line:content
    Handles edge cases like colons in filepaths and binary warnings.
    """
    line = line.strip()
    if not line or "Binary file" in line:
        return None

    # Find first colon with digits after it (format: file:line:content)
    match = re.match(r"^(.+?):(\d+):(.*)$", line)
    if not match:
        return None

    filepath = match.group(1)
    line_num = int(match.group(2))
    content = match.group(3).strip()

    return {
        "file": filepath,
        "line": line_num,
        "match": content[:200],  # Truncate long matches
    }


def batch_grep_scans(patterns: list[dict], project_root: str) -> dict:
    """Execute multiple grep scans and collect results.

    Args:
        patterns: List of pattern dicts (from pattern library).
        project_root: Project root to scan.

    Returns:
        dict with auto_findings (list of finding dicts) and manual_instructions.
    """
    auto_findings = []
    manual_instructions = []

    # Alle grep-Patterns in einem Rutsch: ein Subprozess pro --include-Gruppe
    # statt einer pro Pattern (vorher 32 vollstaendige Dateibaum-Scans).
    # ``code_search`` bleibt als Altform erlaubt (Custom-Patterns in
    # user-Daten), ist aber in der Bibliothek seit 0.6.12 nicht mehr verwendet:
    # die 13 Eintraege mit Regex in scan_query heissen jetzt ``grep``, damit
    # Label und Ausfuehrung uebereinstimmen.
    grep_patterns = [
        p for p in patterns
        if p.get("scan_type") in ("grep", "code_search") and p.get("scan_query")
    ]
    grep_results = grep_batch(grep_patterns, project_root) if grep_patterns else {}

    # Python-Regex-Patterns (scan_type=regex): grep kann sie nicht abbilden
    # (BRE, kein (?x)). Ein Dateibaum-Durchlauf für alle, gleiche Ergebnisform.
    regex_patterns = [
        p for p in patterns
        if p.get("scan_type") == "regex" and p.get("scan_query")
    ]
    if regex_patterns:
        grep_results.update(regex_batch(regex_patterns, project_root))

    for pattern in patterns:
        scan_type = pattern.get("scan_type", "")
        scan_query = pattern.get("scan_query", "")
        scan_file_glob = pattern.get("scan_file_glob", "")
        pattern_id = pattern.get("pattern_id", "")
        name = pattern.get("name", "")
        severity = pattern.get("severity", "P2")

        if scan_type in ("grep", "code_search", "regex") and scan_query:
            matches = grep_results.get(pattern_id) or []
            if matches:
                for m in matches:
                    auto_findings.append({
                        "pattern_id": pattern_id,
                        "severity": severity,
                        "title": name,
                        "file": m["file"],
                        "line": m["line"],
                        "evidence": m["match"],
                        "category": pattern.get("category", "other"),
                        "description": pattern.get("description", ""),
                        "suggested_fix": pattern.get("fix_description", ""),
                    })
                manual_instructions.append(
                    f"✅ {pattern_id} ({name}): {len(matches)} Treffer automatisch erfasst"
                )
            else:
                manual_instructions.append(
                    f"ℹ️ {pattern_id} ({name}): Keine Treffer (grep)"
                )

        elif scan_type in _CODE_INTEL_SCAN_MAP:
            # 🔴 F2: Graceful Degradation — bei Fehler kein Abbruch
            scan_result = _run_code_intel_scan(scan_type, project_root)
            findings = scan_result.get("findings", [])
            tool_status = scan_result.get("tool_status", "unknown")

            if tool_status == "ok" and findings:
                for f_data in findings:
                    auto_findings.append({
                        "pattern_id": pattern_id,
                        "severity": f_data.get("severity", severity),
                        "title": name,
                        "file": f_data.get("file", ""),
                        "line": f_data.get("line", 0),
                        "evidence": f_data.get("evidence", ""),
                        "category": pattern.get("category", "other"),
                        "description": pattern.get("description", ""),
                        "suggested_fix": pattern.get("fix_description", ""),
                    })
                manual_instructions.append(
                    f"✅ {pattern_id} ({name}): {len(findings)} Treffer via {scan_type}"
                )
            elif tool_status == "ok" and not findings:
                manual_instructions.append(
                    f"ℹ️ {pattern_id} ({name}): Keine Treffer ({scan_type})"
                )
            else:
                # 🔴 F2: Tool nicht verfügbar — kein Abbruch, nur Hinweis
                manual_instructions.append(
                    f"⚠️ {pattern_id} ({name}): {tool_status} — Scan übersprungen"
                )

        elif scan_type in ("code_search", "code_diagnostics"):
            manual_instructions.append(
                f"🔧 {pattern_id} ({name}): Bitte führe `{scan_type}` aus: "
                f"{scan_query} (Dateien: {scan_file_glob or 'alle'})"
            )

        else:
            manual_instructions.append(
                f"❓ {pattern_id} ({name}): Unbekannter Scan-Typ '{scan_type}'"
            )

    return {
        "auto_findings": auto_findings,
        "manual_instructions": manual_instructions,
        "auto_count": len(auto_findings),
        "manual_count": len(manual_instructions),
    }


def get_scan_summary(scan_result: dict) -> str:
    """Generate a human-readable summary of scan results."""
    auto_findings = scan_result.get("auto_findings", [])
    manual = scan_result.get("manual_instructions", [])

    lines = []
    if auto_findings:
        # Group by severity
        by_sev: dict[str, list] = {}
        for f in auto_findings:
            sev = f.get("severity", "P2")
            by_sev.setdefault(sev, []).append(f)

        lines.append(f"🔍 {len(auto_findings)} automatische Treffer:")
        for sev in ["P0", "P1", "P2", "P3", "INFO"]:
            if sev in by_sev:
                icon = SEVERITY_ICONS.get(sev, "•")
                lines.append(f"  {icon} {sev}: {len(by_sev[sev])} Treffer")
    else:
        lines.append("🔍 Keine automatischen Treffer")

    if manual:
        lines.append(f"\n📋 {len(manual)} manuelle Scans nötig:")
        for instr in manual:
            lines.append(f"  {instr}")

    return "\n".join(lines)
