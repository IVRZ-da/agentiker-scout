# 🔍 agentiker-scout — Hermes Plugin

> Bug-hunt plugin with shared pattern pipeline.
> 14 tools across 1 domain — vulnerability scanning via the `bughunt` namespace dispatcher (`op=...`).
> (Research lives in Firecrawl MCP + fts5_memory scope `research`; code analysis lives in agentiker-code-intel: `code_meta op=framework`, `code_review op=ui_gap`.)

## 📋 Table of Contents

- [✨ Why?](#-why)
- [🚀 Quick Start](#-quick-start)
- [🛠 Tools](#-tools)
- [📦 Installation](#-installation)
- [🏗 Architecture](#-architecture)
- [🧪 Development](#-development)
- [🤝 Contributing](#-contributing)

---

## ✨ Why?

Hermes comes with basic search and read tools. When you need structured vulnerability scanning — patterns, sessions, triage, verify, reports — you'd normally juggle multiple tools and manual workflows.

**Scout covers one capability** (analysis moved to ``agentiker-code-intel`` and research to Firecrawl MCP + fts5_memory with the 2026-12-21 consolidation):

| Domain | What it does |
|--------|-------------|
| **Bug-Hunt** | Automated pattern-based vulnerability scanning — find bugs, triage, verify fixes, track history |

The **shared pattern pipeline** feeds custom patterns from bug-hunt sessions into future scans; code-scanning patterns live in code_intel (``code_review op=security_scan``).

---

## 🚀 Quick Start

### Installation
```bash
cd ~/.hermes/plugins
git clone https://github.com/IVRZ-da/agentiker-scout.git
cd agentiker-scout
# Nur die Laufzeit-Abhaengigkeiten. Das Plugin selbst laedt Hermes aus DIESEM
# Verzeichnis — `pip install .` legt bewusst KEINEN Code ab (siehe pyproject:
# packages = []), sonst wuerde eine Kopie in site-packages die Verzeichnis-
# Fassung verschatten und nach Updates veralteten Code ausliefern.
pip install "PyYAML>=6.0,<7" "packaging>=23.0,<27"
```

### Bug-Hunt starten
```python
session = bug_hunt_start(project="/path/to/project", scope="quick")
bug_hunt_scan(session_id=session["session_id"], patterns=["security", "errors"])
bug_hunt_report(session_id=session["session_id"], format="markdown")
```

### Cross-Plugin: code-intel Findings scouten
```python
code_review(op="security_scan", path="src/")   # code_intel
bug_hunt_pattern(action="list_categories")      # scout
```


---

## 🛠 Tools

<!-- README_AUTO -->

[![Version](https://img.shields.io/badge/version-0.6.71-blue.svg)]() [![Tests](https://img.shields.io/badge/tests-2366%20tests-green.svg)]() [![License](https://img.shields.io/badge/license-MIT-green.svg)]()

**Version:** 0.6.71

**Tests:** 2366 tests

**Tools (14):**


### Bug-Hunt — Vulnerability Scanning (14 Tools)

| Tool | Description |
|------|-------------|
| `bug_hunt_start` | Open a bug-hunt session for a project before you record anything. |
| `bug_hunt_finding` | Record one bug finding inside an existing session. |
| `bug_hunt_list` | List findings of a session, optionally filtered by severity, status, category or file. |
| `bug_hunt_close` | Close a bug-hunt session with a summary and persist the final state (status, summary, counts) to the fts5 memory. |
| `bug_hunt_delete` | Delete a bug-hunt session file — also an unreadable/damaged one that load_session() cannot open and save_session() refuses to overwrite. |
| `bug_hunt_scan` | Run the automated pattern scan against a project and create findings from matches. |
| `bug_hunt_triage` | Classify findings: set a workflow status (triaged, false_positive, fixed, . |
| `bug_hunt_verify` | Mark findings as verified after you reproduced or confirmed them. |
| `bug_hunt_fix` | Build a fix prompt for one finding (and optionally persist a manual instruction as suggested_fix). |
| `bug_hunt_report` | Render the session report as markdown or JSON, optionally grouped by severity, category or file. |
| `bug_hunt_export` | Export a session report to a file on disk. |
| `bug_hunt_history` | List past bug-hunt sessions with project, date, status and finding counts. |
| `bug_hunt_pattern` | Read or manage the pattern catalogue: list patterns, show one in detail, list categories, or save a new custom pattern from a confirmed finding. |
| `bug_hunt_stats` | Summarise a session: findings by severity, by status, by category and the top affected files. |

### Recent Changelog

## [0.6.71] — 2026-12-21

Konsolidierung: die research-Domain ist entfernt. Recherche laeuft ueber Firecrawl MCP
+ fts5_memory; der Altbestand (25 results, 12 plans) wurde nach fts5_memory migriert
(scope `research`, origin `scout-research/<id>`).

- Entfernt: `research/` (17 Ops: planner, fetcher, orchestrator, hooks, tools),
  `shared/patterns_research.py`, research-Hooks in `_register_hooks`, `fmt_research_status`,
  research-Caches, research-Pfade in `shared/paths.py`, research-Tests (`tests/test_research/`
  und 14 Einzeldateien).
- `namespaces.GROUPS`/`DOMAIN_PREFIXES`, `shared/tool_registry.DOMAINS`, `shared/usage`,
  `shared/memory.DOMAINS` → nur noch `bughunt` (14 Tools, 1 Dispatcher).
- `shared/memory.py`: `_get_research_session`/`persist_research` entfernt;
  `_bughunt_summary` traegt jetzt das Feld `project` (Suche nach Projektnamen).
- `shared/intent.py`: research-Hint verweist auf Firecrawl MCP + fts5_memory (scope research).
- `shared/tool_alias.py`: unveraendert (code_framework/code_ui_gap bleiben).
- `shared/cache.py`: analysis/research-Caches entfernt.
- `scout_tool_registry.json` (14 Tools), README, SKILL.md, plugin.yaml (provides_tools nur
  bughunt), Pre-Commit-MODULE_TEST_MAP, Lint/README-Skripte, Evals-Golden-Tasks (5 lokale
  bughunt-Tasks) nachgezogen; 2365 Tests gruen.

## [0.6.70] — 2026-12-21

Konsolidierung: die analysis-Domain ist entfernt — Code-Analyse lebt in
agentiker-code-intel (code_meta op=framework, code_review op=ui_gap; 0.6.151).
Scout hat nur noch die zwei Dispatcher bughunt und research (31 Tools).


## [0.6.69] — 2026-12-21

### Konsolidierung D: Nutzungs-Messung mit Fehlerflag wie code_intel

- `shared/usage.py`: `_is_error()` aus code_intel übernommen — Fehlerflag aus dem
  Host-Vertrag (`status` ok/error, `error_type`, `error_message`, `is_error`,
  `error`) statt nur `error`/`is_error`. Jede Zeile traegt jetzt zusaetzlich
  `status`. Vorher stand in jeder Zeile `error=false`, auch bei gescheiterten
  Aufrufen.
- Tests (`tests/test_usage_log.py`): 6 neue Faelle (status error/ok, Alias-Werte,
  error_type ohne status, explizite Flags, `args`-Schluessel).

<!-- END README_AUTO -->

---

## ⚠️ Limitations

| Limitation | Description |
|------------|-------------|
| **Bug-Hunt False Positives** | Automated pattern-based scanning may produce false positives; findings should be manually triaged before action. |
| **Tool Dependencies** | Some bug-hunt features require `ast-grep`, `tree-sitter`, and `ruff` to be installed alongside the plugin. |

---

## 🔄 Subagent-Integration

Scout plugin tools can be called directly by subagents. When a subagent runs a bug-hunt task, it uses the Scout `bughunt` namespace dispatcher (`op=...`) or the legacy `bug_hunt_*` names (`SCOUT_NAMESPACES=0`):

- `bughunt(op="start"|"finding"|"scan"|"triage"|"verify"|"fix"|"report"|"export"|"history"|"pattern"|"stats"|"list"|"delete"|"close")`

**Empfohlene Workflows:**

1. **Bug-Hunt Sub-Agent:** `bughunt(op="start", project=…)` → `bughunt(op="scan", session_id=…)` → `bughunt(op="report", session_id=…)`
2. **Research** läuft nicht mehr über Scout: Firecrawl MCP (`firecrawl_search`, `firecrawl_scrape`, `firecrawl_extract`) + fts5_memory (scope `research`)
3. **Code-Analyse** läuft über agentiker-code-intel (`code_search`, `code_meta op=framework`, `code_review op=ui_gap`)

> **Inspired** by [agentiker-code-intel](https://git.agentiker.de/johannes/agentiker-code-intel) — shared pattern pipeline concept

---

Enable the plugin in `~/.hermes/config.yaml`:

```yaml
plugins:
  enabled:
    - scout
```

Then install dependencies:

```bash
# Ins Hermes-Venv installieren (vom Plugin-Ordner aus)
cd ~/.hermes/plugins/agentiker-scout
~/.hermes/hermes-agent/venv/bin/pip install -e .

# Oder via Script
./scripts/install-deps.sh
```

**Dependencies:** `rich>=13.0`, `PyYAML>=6.0`, `packaging>=24.0`

---

## 🏗 Architecture

```
┌─────────────────────────────────────────────────────┐
│                     Scout Plugin                     │
├──────────────────────────┬──────────────────────────┐
│        Bug-Hunt          │   Shared Pattern Pipeline │
│        14 Tools          │   (patterns_core.py)      │
│                          │   • 67 Built-in Patterns  │
│ • Start/Finding          │   • Custom Patterns       │
│ • Scan/Patterns          │   • Framework-Aware       │
│ • Triage/Verify          │                           │
│ • Fix/Report/Export      │   Persistence             │
│ • History/Stats/List     │   • fts5 memory           │
│ • Close/Delete           │   • SQLite (Patterns)     │
└──────────────────────────┴──────────────────────────┘
```

**Key design decisions:**
- **Intent-Priority-Scoring** — `bug > research` — a bug-hunt intent wins over the research hint
- **Shared Pattern Pipeline** — Patterns aus Bug-Hunt-Sessions fliessen in spaetere Scans
- **Single pre_llm_call Hook** — ein Hook statt frueher drei Domain-Hooks
- **Tool names** — `bughunt(op=…)` als Dispatcher (default), `bug_hunt_*` als Legacy (`SCOUT_NAMESPACES=0`)
```

**Key design decisions:**
- **Intent-Priority-Scoring** — `bug > research` — when multiple domains could handle a query, the highest-priority handler wins
- **Shared Pattern Pipeline** — Patterns aus Bug-Hunt und Research
- **Single pre_llm_call Hook** — one hook handles all 3 domains instead of 3 separate hooks
- **Tool name compatibility** — `bug_hunt_*` und `research_*` bleiben erhalten; die analysis-Domain ist in code_intel aufgegangen

---

## 🧪 Development

```bash
cd ~/.hermes/plugins/agentiker-scout

# Run tests
python3 -m pytest tests/ -q --tb=short

# Ruff Lint
python3 -m ruff check . --select F,E,T,W,I

# Pre-Commit Hook aktivieren
git config core.hooksPath .githooks
```

Aktuell: **siehe Test-Badge oben** — die Zahl wird von `scripts/generate_readme.py --check`
aus der echten Sammlung erzeugt, damit sie nicht driftet. Pre-Commit-Hook erzwingt Tests
und Coverage.

---

## 📄 Changelog

See `CHANGELOG.md` for full release history.

---

## 🤝 Contributing

1. Fork the repo
2. Create a feature branch
3. Add tests for your changes
4. Run `python3 -m pytest tests/ -q` — all tests must pass
5. Open a PR

See `CONTRIBUTING.md` and `BRANCHING.md` for details.

## 📄 License

[MIT](LICENSE)

## Compatibility

Tested against **Hermes Agent v0.23.1** (Python 3.13 and 3.14).

- `pre_llm_call` is called with `user_message` + `conversation_history` (Hermes >= 0.23);
  the plugin also still accepts the legacy `messages` kwarg.
- Manifest v2 (`manifest_version: 2`) with generated `provides_tools` / `provides_hooks`:
  `python3 scripts/gen_manifest_capabilities.py` (add `--check` in CI).
- Tool dispatch goes through `ctx.dispatch_tool` (public plugin API) - no `sys.modules`
  patching of Hermes core packages.
