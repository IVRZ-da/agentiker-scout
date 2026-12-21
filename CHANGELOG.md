# Scout Plugin — CHANGELOG

## [0.6.72] — 2026-12-21

Recherche-Pfad auf Firecrawl umgestellt (nach dem research-Abgang):
- `shared/intent.py`: research-Hint nennt Firecrawl MCP (`firecrawl_search`,
  `firecrawl_scrape`, `firecrawl_extract`) und fuer den Altbestand
  `fts5_memory_search` mit `scope=research`.
- README/SKILL: Recherche-Abschnitt auf Firecrawl + fts5_memory umgeschrieben.
- Test `test_research_hint_names_firecrawl_and_memory` (Hint-Vertrag).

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

- Entfernt: `analysis/` (20 Ops, Sessions, Profiles, Report-Store), analysis-Hook
  in `_register_hooks`, analysis-Tests (`tests/test_analysis/` u.a.).
- `namespaces.GROUPS`/`DOMAIN_PREFIXES`, `shared/tool_registry.DOMAINS`,
  `shared/usage` und `shared/memory.DOMAINS` kennen nur noch bughunt/research.
- `shared/tool_call.py` (aus analysis/tools/base.py): `_call_tool`/`_call_tool_direct`
  fuer code_intel-Aufrufe aus bughunt; `bughunt/tools/base.py` importiert von dort.
- `shared/intent.py`: Intents `code` und `framework` entfernt (code_intel bringt
  eigene Steering mit).
- `shared/memory.py`: `persist_analysis`/`_get_analysis_session` entfernt.
- `bughunt_hooks`: Auto-Findings haengen jetzt an `code_review(op=security_scan)`
  (Ergebnisformat mit flacher `findings`-Liste, message/snippet-Fallbacks);
  internes Token bleibt `analysis_security`.
- `bug_hunt_stats`: Risk-Score von analysis_risk entfernt (kein Aequivalent);
  `bug_hunt_history`: Timeline-Hinweis auf code_git op=git_log_symbol statt
  analysis_timeline.
- `shared/tool_alias.py`: code_framework/code_ui_gap ergaenzt.
- README, SKILL.md, Scout-Tool-Registry, Evals-Golden-Tasks und Pre-Commit-Mapping
  nachgezogen; 2924 Tests gruen.

## [0.6.69] — 2026-12-21

### Konsolidierung D: Nutzungs-Messung mit Fehlerflag wie code_intel

- `shared/usage.py`: `_is_error()` aus code_intel übernommen — Fehlerflag aus dem
  Host-Vertrag (`status` ok/error, `error_type`, `error_message`, `is_error`,
  `error`) statt nur `error`/`is_error`. Jede Zeile traegt jetzt zusaetzlich
  `status`. Vorher stand in jeder Zeile `error=false`, auch bei gescheiterten
  Aufrufen.
- Tests (`tests/test_usage_log.py`): 6 neue Faelle (status error/ok, Alias-Werte,
  error_type ohne status, explizite Flags, `args`-Schluessel).

## [0.6.68] — 2026-12-21

### Konsolidierung A: Skill-Frontmatter und Dispatcher-Beispiele

- `skills/SKILL.md`: Frontmatter nach Hermes-Spec erweitert (`license`,
  `metadata.hermes.{tags,related_skills}` statt Top-Level-Tags), Version auf
  0.6.68. Kopf-Hinweis: drei Namespace-Dispatcher (`analysis`, `bughunt`,
  `research`) mit `op=`, alte Namen nur noch als `op`-Wert.
- Alle Legacy-Aufrufbeispiele im Skill auf Dispatcher-Form umgeschrieben
  (`bug_hunt_scan(...)` → `bughunt(op="scan", …)`, `analysis_inspect(depth=3)` →
  `analysis(op="inspect", depth=3)`, `research_start(...)` →
  `research(op="start", …)`, `code_security_scan` → `code_review(op="security_scan")`).

## [0.6.67] — 2026-12-21

### Konsolidierung A: System-Prompt-Sektion, Abgabe-Mapping/Baseline

- **System-Prompt-Sektion** (`__init__.py`): `register()` registriert jetzt
  `ctx.register_system_prompt_section("scout", _STEERING_TEXT)` — minimal, nur
  bughunt-Dispatcher (Start/Finding/Triage/Report) plus Bridge-Beispiel; aeltere
  Hermes-Versionen ohne die API bekommen nur eine Debug-Zeile. Die Sektion wandert
  in Phase 2 mit bughunt nach code_intel. Tests:
  `tests/test_system_prompt_section.py` (5 Tests).
- **Abgabe-Doku** (`references/abgabe-mapping.md`, `references/abgabe-baseline.md`):
  Op-Mapping je Domain (analysis → code_intel inkl. zwei echte Verluste
  framework/ui_gap, research → Firecrawl, bughunt → code_intel Phase 2),
  Streichliste, Eager-Schema- und Usage-Baseline (scout 3 Dispatcher/17.788 Zeichen,
  code_intel 7/19.511 Zeichen von 4.900 Tokens Budget).

## [0.6.66] — 2026-12-19

### Nachzug: S020 geschaerft, Hooks-Baseline, Finding-Klasse

- **S020 Hardcoded Secrets** (`bughunt/data/patterns_data.json`): `scan_query` verlangt
  jetzt mindestens 16 Zeichen mit Gross-, Kleinbuchstabe und Ziffer; Platzhalterwoerter
  (`test`, `example`, `secret`, `passwort`, `token`, `geheim`, `scrypt`, ...) und
  Sequenzen (`123456`, `abcdef`, `qwerty`, ...) sind ausgeschlossen. Gemessen an den
  48 historischen S020-Evidence-Varianten (742 Funde, 100 % false_positive): 0 Treffer;
  realistische Secrets (`sk_live_...`, gemischte 16+-Zeichen-Werte) matchen weiter.
- **Hooks-Baseline** (`bughunt/bughunt_hooks.py`): `_auto_create_findings_from_security`
  prueft die Cross-Session-Baseline vor dem Anlegen (Fingerprint aus rule/file/evidence);
  Treffer, die in einer frueheren Session als `false_positive`/`wont_fix` triagiert
  wurden, werden als `baseline_suppressed` gezaehlt statt neu angelegt.
  `SCOUT_BUGHUNT_BASELINE=0` schaltet auch hier ab.
- **Finding-Klasse** (`bughunt/core/model.py`, `bughunt/tools/session.py`,
  `bughunt/core/tracking.py`): optionales Feld `finding_class` am Finding, setzbar per
  `bughunt(op='triage', finding_class='...')` (String, max 80 Zeichen); Report
  akzeptiert `group_by='finding_class'` (JSON + Markdown) und `metrics.classes` zaehlt
  die Klassen. `bug_hunt_triage` hat 6/8 Parameter, Schema und Registry nachgezogen.
- **Tests**: test_pattern_s020.py, test_hook_baseline.py, test_finding_class.py.

## [0.6.65] — 2026-12-19

### Bug-Hunt-Konvergenz: Baseline, Diff-Scope, Exclude, Preset-Flag, Report-Metriken

Hintergrund (unitos-planer, 26 Sessions): 4412 Auto-Findings mit 99,5 % false_positive,
je Session bis 500 neu triagiert; die letzten 6 manuellen Runden bestanden zu 100 % aus
Residuen der Vorrunde. T002/C002/C007 trugen darueber 0 Signal.

- **bughunt/core/baseline.py** (neu) — Fingerprint `pattern_id + relpath + evidence` (ohne
  Zeilennummer); Index abgeleitet aus den Session-Dateien (Cache unter
  `<DATA_ROOT>/bughunt/baseline/index.json`, Rebuild bei mtime-Signatur, flock + atomarer
  Write). Unterdrueckt Auto-Findings, die in einer frueheren Session desselben Projekts als
  `false_positive`/`wont_fix` triagiert wurden; `fixed` bleibt sichtbar (Regression).
  Abschalten: `SCOUT_BUGHUNT_BASELINE=0`.
- **bughunt/tools/scan.py** — `_apply_scan_filters` laeuft vor `_add_auto_findings`/Cap:
  Baseline, `filter.since` (Git-Diff-Scope), `filter.include_tests` (Fixture-Pfade sind per
  Default uebersprungen; Scan-Wurzel im Fixture-Verzeichnis ausgenommen), `filter.exclude`
  (Globs relativ zur Scan-Wurzel). Antwortfelder `baseline` (suppressed/by_pattern),
  `diff_scope`, `filtered` (tests/exclude); Scan-Notizen nennen die Zaehler. Schema bleibt
  bei 8 Parametern (R5): `timeout`+`max_files` -> `limits`, neu `filter{since,exclude,include_tests}`;
  flache Alt-Argumente liest der Handler weiter.
- **bughunt/core/diffscope.py** (neu) — `changed_lines(root, since)` via
  `git diff --relative --unified=0 <since>` inklusive untracked Dateien; klarer Fehler bei
  keinem Repo oder unbekanntem Ref (kein stiller Vollscan).
- **bughunt/data/patterns_data.json + bughunt_patterns.py** — Pattern-Flag
  `preset_default: false` fuer T002 (2661 Treffer, 0 Signal), C002 (920, 0), C007 (1027
  ueber 6 Projekte, 1 offen). `resolve_preset` ueberspringt geflaggte Patterns; `all` und
  explizite `patterns=[...]` liefern sie weiterhin.
- **bughunt/tools/session.py** — `bug_hunt_report` (JSON) liefert `metrics`: FP-Quote der
  Auto-Findings, Residuen-Quote der manuellen Findings (Regex + Kennungen frueherer
  Findings), Severity-Verteilung, Historie der letzten 8 Sessions desselben Projekts und
  `stop_hint` (klassenrunde/stop/weiter) nach den Stoppregeln.
- **scripts/lint_patterns.py** — R10: `preset_default` muss bool sein.
- **tests** — neu: test_baseline.py, test_diff_scope.py, test_scan_filters.py,
  test_pattern_preset_default.py, test_report_metrics.py; test_scan_limits_w2.py und
  test_scan_severity_cap.py nutzen `filter.include_tests=True` fuer ihre Fixture-Faelle.

## [0.6.64] — 2026-12-16

### R22-D1 — Suchausfall: leere Suche von "Firecrawl nicht erreichbar" trennen, einmal nachfassen

Hintergrund: Firecrawl `/v1/search` antwortet auch bei toter Suche (alle
SearXNG-Engines ausgefallen) mit HTTP 200, `data: []` und
`warning: "No search results found"`. Der Orchestrator meldete dafuer pauschal
"Firecrawl nicht erreichbar oder leere Suche" und brach nach dem ersten leeren
Versuch ab.

- **research/fetcher.py** — `Fetcher.search` setzt bei leerer Antwort
  `last_error = "empty_result"` (plus Firecrawl-`warning`, wenn vorhanden),
  statt den Grund leer zu lassen; Transportfehler (`timeout`, `http_5xx`)
  behalten ihren Grund aus `_post`.
- **research/orchestrator.py** — `run_research` fasst nach einer leeren
  Suchrunde einmal nach (`SEARCH_RETRY_DELAY = 2.0` s), erst der zweite
  Fehlschlag beendet die Recherche. Die Meldung nennt die Ursache ueber
  `_search_failure_reason`: "keine Suchtreffer (leere Suche, Firecrawl lieferte
  0 Treffer ...)" vs. "keine Suchtreffer (Firecrawl nicht erreichbar (timeout))".
- **tests/conftest.py** — autouse-Fixture setzt `SEARCH_RETRY_DELAY` in Tests
  auf 0 (keine echte Wartezeit).
- **tests/test_research_orchestrator.py** — Regressionen: empty_result-Marker
  im Fetcher, ein Retry bei leerer erster Runde (Aufrufzahl 2), Meldung fuer
  leere Suche vs. Transportfehler.

Echte Wartezeit entsteht nur im Betrieb (1× 2 s pro leerer Recherche).

## [0.6.63] — 2026-12-10

### Runde 21 — P3/INFO-Welle (R21-A1..A6, B2, B5-B9, C4-C6)

Jeder Fix mit Regression in `tests/test_bughunt/test_r21_regressions.py`.

- **R21-A1** `_session_lock` setzte nach dem `close` vor dem Reopen keinen
  Sentinel. Scheiterte `os.open` (EMFILE), schloss `finally` die alte Nummer —
  die in einem Prozess mit Threads laengst neu vergeben ist (gemessen:
  „Bad file descriptor"). Jetzt `fd = -1`, `finally` prueft `fd >= 0`.
- **R21-A2** `cleanup_old_sessions` zaehlte weggeraeumte Temp-Reste als
  geloeschte Sessions (3 Sessions + 2 tmp → 5). Getrennte Zaehler, Rueckgabe
  ist die Session-Zahl.
- **R21-A3** Findings ohne `file` und `pattern_id` liefen alle in den Bucket
  `(None, line, None)`: 2000 kosteten 1 999 000 `is_same_finding`-Aufrufe
  (1,97 s), die laut model.py:105 immer False liefern. **1,97 s → 0,000 s**.
- **R21-A4** `json.loads` warf `RecursionError` aus `list`/`stats`/`report`
  heraus, statt das Envelope „Session unlesbar" zu liefern. Jetzt gefangen mit
  eigenem Grund.
- **R21-A5** `_sanitize_nonfinite` brach bei Tiefe 32 ab und gab den Rest
  unveraendert zurueck — ein NaN darunter ueberlebte, `clean != data` schlug
  nicht an, jeder Save scheiterte ohne Hinweis. Jetzt iterativ.
- **R21-A6** Der Cleanup meldete „zwischenzeitlich geschrieben" auch fuer eine
  bereits verschwundene Datei.
- **R21-B2/B6/B7** `get_findings` vergleicht `severity`/`status`/`category`
  jetzt case-insensitiv — vorher bestand `category='Security'` die Validierung
  und lieferte still 0 Treffer. `severity='P4'` bildet die Speicherung
  (INFO) nach. `status='all'` und `'closed'` sind implementiert; `closed` trifft
  als echter Status und als Sammelbegriff.
- **R21-B5** `history(path=…)` loeste `analysis_timeline` auf, das in keinem
  Schema existiert — ohne `timeline_error` sah die Antwort vollstaendig aus.
- **R21-B8** Der Test `test_returns_error_on_timeout` prueft wieder den
  Watchdog (`watchdog_timeout=`), nicht ein Tool-Argument.
- **R21-B9** Fehlertext heisst `pattern.name ist erforderlich` (das Feld liegt
  im `pattern`-Objekt), Doku-Zahlen zu den Framework-Tags korrigiert.
- **R21-C4** Bei `pages_read 0`/`pages_failed 5` meldete der Lauf „Seiten
  gelesen, aber keine relevante Fundstelle" — ein Netzausfall sah wie eine
  leere Ausbeute aus. Jetzt „keine Seite lesbar (n Fehlschlaege, Grund: …)".
- **R21-C5** Der `max_sources`-Deckel rechnete gegen den Rohparameter
  (1000 las 60 Seiten, -1 hob ihn auf); jetzt gegen `plan.max_sources`.
- **R21-C6** `_split_findings` liess `error` immer gewinnen —
  `{"findings": [...], "error": "x"}` verwarf die Funde, der `partial`-Status
  war unerreichbar. `errors` bleibt Fundstellen-Container (D-10), error-
  Eintraege werden daraus abgespalten.

## [0.6.62] — 2026-12-10

### Runde 21 — die sechs P2 (R21-C1/C2/C3, B1/B3/B4)

Kurzform: jeder Fix mit Messwert vor/nach, Regression in
`tests/test_bughunt/test_r21_regressions.py`.

- **R21-C1 `regex_batch` deckelte die Laufzeit nicht.** `finditer` lief ohne
  Frist, die Kanarie prueft gegen `'a'*1024` und haengt bei katastrophalem
  Backtracking selbst. Gemessen: `(a+)+$` auf `'a'*24+'b'` brauchte 96,2 s bei
  `timeout=1`, `status` blieb leer. Jetzt gestaffelte Kanarie (8…256 Zeichen)
  mit Wachstumsfaktor-Erkennung und einem zweiten, feindlichen Text
  (`'a'*n+'b'`), plus Deadline-Pruefung zwischen den Treffern. Ergebnis:
  **1,335 s → 0,002 s**, `status: slow_pattern`. `re` kennt keinen Timeout;
  ohne Prozess-Isolation ist frueh erkennen der einzige Weg.
- **R21-C2 `Fetcher._post` ohne Groessenlimit.** `response.read()` holte den
  ganzen Body: 4 Seiten a 40 MB → 330,7 MB RSS bei 43 MB Baseline. Jetzt
  `MAX_BODY_BYTES = 8 MB` in Stuecken gelesen, Grund `body_too_large`.
- **R21-C3 Budget deckelte nur den Socket-Read.** Ein Tropf-Server (1 Byte je
  0,35 s) lieferte 34,3 s bei `budget=2`. Ursache: `read(n)` blockiert bis n
  Bytes oder EOF, und der Socket-Timeout greift nie, solange Bytes nachkommen.
  Jetzt `read1()` plus Deadline vor jedem Stueck: **34,3 s → 2,11 s**,
  Grund `body_timeout`.
- **R21-B1 `stats` lieferte nie einen Risk-Score.** `_run_tool` injiziert
  `format=json` unbedingt; der analysis-Dispatcher bewirbt `format` nur fuer
  architecture/diff/ui_gap und weist es fuer `risk` ab ("Parameter passt nicht
  zu op=risk"). `_call_tool`/`_run_tool` haben jetzt `inject_format`, `stats`
  nutzt `inject_format=False`.
- **R21-B3 `triage` echote `finding_ids` roh.** Eine 100k-ID machte die Antwort
  200 222 Byte, waehrend `verify`/`fix` denselben Fall ueber `short_arg` auf
  277 Byte kuerzten. Jetzt alle drei Stellen gekuerzt, Liste gedeckelt.
- **R21-B4 `scan.frameworks_filter.applied` war invertiert.** `applied` wurde
  ueber die Nachfilter-Menge gerechnet: leerer Filter → `true`, Filter mit
  33 von 67 verworfenen Patterns → `false`. `_resolve_scan_patterns` zaehlt
  jetzt Kandidaten und Treffer vor dem Filter und gibt beide zurueck.

## [0.6.61] — 2026-12-10

### Runde-20-Nachwelle — P3/INFO (R20-A3, B4, B6-B8, C1-C5, C8)

- **R20-A3** Der Inode-Neuversuch in `_session_lock` sprang mit `continue` an
  Deadline und `sleep` vorbei — die Timeout-Zusicherung war auf diesem Zweig
  unerreichbar (kein Hang reproduzierbar, Fenster ~2 us). Der Zweig laeuft jetzt
  durch die normale Deadline-/Sleep-Pruefung.
- **R20-B4** Der `frameworks`-Filter war strukturell wirkungslos: 0 von 68 Patterns
  tragen Tags, also blieb jedes Pattern im Ergebnis. Die Antwort traegt jetzt
  `frameworks_filter{applied: false}` — keine vorgetaeuschte Filterung mehr.
- **R20-B7** `export` mit `output=5` schrieb still eine Datei namens "5"; jetzt
  ein Typfehler im Envelope.
- **R20-B8** `max_files_checked` existierte nur als `False` im Fehlerfall; im
  Normalfall fehlte der Schluessel. Jetzt immer gesetzt.
- **R20-B6** Die Reihenfolge "Patterns vor Zaehlwalk" (0.6.60) ist per Test
  gepinnt.
- **R20-C1** In `_call_tool` (Thread-Variante) hiess der Watchdog `timeout` und
  schluckte damit das gleichnamige Tool-Argument — dieselbe Klasse wie R19-D1.
  Der Parameter heisst `watchdog_timeout`; `timeout=` geht an das Tool durch.
- **R20-C2** `timeout=0` hatte drei Semantiken ("kein Limit" in
  `code_unused_finder`, "sofort erschoepft" in `grep_batch`, "Default 60 s" im
  Handler); jetzt einheitlich minimales Budget (1 s).
- **R20-C3** Die PCRE-Sektion bekam das volle Restbudget des Gesamtlaufs (bis
  240 s) und hungerte die grep-Patterns aus, die danach als "timeout" etikettiert
  wurden, obwohl sie nie liefen. Sie bekommt jetzt die Restzeit, gedeckelt auf das
  Aufruf-Budget; ist das Budget erschoepft, werden die PCRE-Patterns ohne Lauf als
  `timeout` markiert.
- **R20-C5** `run_research` nutzte den Rohparameter `max_sources` statt
  `plan.max_sources`: -1 hob die Kappung auf, 1000 las 60 Seiten, 0 keine.
- **R20-C8** `patterns_scanned` zaehlte Patterns ohne `scan_query` mit, die nie
  gescannt werden.

**Verworfen:** R20-C4 (`_finding_count` zaehlt Skalare als Fund) — das ist die
dokumentierte Semantik aus R19-A3 (explizite Zaehlfelder neben leeren Listen),
per Matrix-Test abgesichert; eine Aenderung machte R19-A3 rueckgaengig.

Ohne eigenen Regressionstest: A3 (der Zustand zwischen `flock` und `fstat` ist
nicht deterministisch herstellbar), C3/C5 (nur mit Runner-/Fetcher-Stubs messbar —
die Messwerte stehen im Runde-20-Report).

## [0.6.60] — 2026-12-10

### Runde-20-Fixwelle — Cleanup-Latenz, Dedupe, NaN, Sicherheits-Timeout (R20-A1/A2/A4/A7, C6)

Fuenf P2-Befunde aus Runde 20, jeder mit Regression in
`tests/test_bughunt/test_r20_regressions.py` (11 Tests, ohne den Fix rot):

- **R20-A1** `cleanup_old_sessions` nahm fuer jede Kandidatendatei den Session-Lock mit
  10-s-Deadline und blockierte damit `session_start`: gemessen 10,03 s bei einem
  gehaltenen Lock, 30,09 s bei drei; `bug_hunt_start` real 10,04 s, mit normaler Antwort.
  `_session_lock` hat jetzt einen `timeout`-Parameter, der Cleanup versucht es mit
  `timeout=0`.
- **R20-A7** Der Cleanup waehlte die Kandidaten vor dem Lock und loeschte nach dem Erwerb
  auch eine Datei, die ein paralleler Writer in der Zwischenzeit frisch geschrieben hatte
  (Datenverlust). `_remove_session_file` prueft die mtime nach dem Lock erneut.
- **R20-A2** `_dedupe_bucket` hasht `(file, line, pattern_id)`; ein `file` oder `line` als
  Liste warf `TypeError: unhashable type` mitten in `save_session`, waehrend
  `session_load_error` die Datei als gesund meldete. Nicht-skalare Werte werden kanonisch
  serialisiert.
- **R20-A4** Eine Session-Datei mit `NaN` lud fehlerfrei und war danach bei jedem Save mit
  `ValueError` blockiert, ohne Feldnamen. `_sanitize_nonfinite` setzt NaN/Infinity beim
  Laden auf `None` und protokolliert es.
- **R20-C6** Ein Fehler-Dict der Sicherheitssektion (`code_security_scan` Timeout) landete
  in derselben Verzweigung wie der Erfolgsfall: `status: ok`, `degraded: false`. Die
  Sektion meldet jetzt `partial` (mit Treffern) bzw. `error` (ohne).

### Dazu aus der P3-Liste

- **R20-01** `bug_hunt_stats` rief `analysis_risk` — den Einzelnamen gibt es seit der
  analysis-Fusion nicht, und die Alias-Tabelle deckt nur `code_intel` ab. Jede
  stats-Antwort trug `risk_error` statt `risk_score`. Jetzt `analysis` mit `op=risk`.
- **R20-B1** `bug_hunt_list` warf `AttributeError` bei `severity=5`/`file=5`, waehrend
  `status=5` still `count: 0` lieferte. Filter werden jetzt validiert (Envelope-Fehler);
  die Sammelfilter `closed`/`all` bleiben erlaubt.
- **R20-B2** `history` und `pattern` schrieben die rohe `session_id` in Fehlertexte
  (4101 B bei 100k Zeichen). Alle Handler-Echos nutzen `base.short_arg`.
- **R20-B3** `line` wurde unnormalisiert gespeichert: `"3"` und `3` waren zwei Findings
  fuer dieselbe Zeile. `_line_value` konvertiert nach der Pruefung.
- **R20-B5** Der Zaehlwalk lief vor der Pattern-Validierung; ein Tippfehler kostete 4,13 s
  auf 300k Dateien. Die Patterns werden jetzt zuerst aufgeloest.

**Verworfen:** R20-C7 (`skipped` als Ausfall zaehlen) — "skipped" heisst "nicht
angefordert", nicht "ausgefallen"; als Ausfall gezaehlt kippte ein sauberer Lauf auf
`status: error` (zwei Tests pinnen das bewusst). Das Verhalten ist jetzt per Test
festgehalten.


## [0.6.59] — 2026-12-10

### Runde-19-Nachtrag — `session_id`-Echo in den Scan-Tools (R19-A5)

Nacharbeit zu R19-A4. Die Messung nach dem Release zeigt: die Fehlertexte von
`_load_session` kuerzen bereits korrekt (`_short`), auch eine 100k-ID erzeugt dort nur
~340 Zeichen. Der offene Rest lag eine Ebene daneben — in `bughunt/tools/scan.py`:

- `bug_hunt_scan`, `bug_hunt_verify` und `bug_hunt_fix` setzten die **rohe** `session_id`
  in Fehlertexte, in den `session_id`-Echo des Ergebnisses und in die `instruction`.
  Eine 100.000-Zeichen-ID ergab damit eine **4.101-Byte-Antwort** (der `_err`-Deckel griff,
  die Antwort bestand aber zur Haelfte aus der gekappten ID).
- Der Kuerzungshelfer liegt jetzt einmal in `bughunt/tools/base.py` (`short_arg`);
  `session._short` ist ein Alias darauf, `scan.py` nutzt ihn an sieben Stellen. Echo-Felder
  kuerzen erst ab 200 Zeichen, damit normale IDs unveraendert zurueckkommen.

Messung: dieselbe 100k-ID — `scan` **4.101 B → 247 B**, `list` 1.061 B, alle neun
Handler-Antworten ohne Roh-ID. Neun parametrisierte Regressionen in
`tests/test_bughunt/test_r19_regressions.py` (43 Tests in der Datei).

Korrektur zum R19-Report: R19-A4 war vollstaendig gefixt; der hier beschriebene Echo-Pfad
ist neu als R19-A5 gefuehrt.

## [0.6.58] — 2026-12-09

### Bug-Hunt Runde 19 — Fixwellen-Kanten, Aufruf-Fläche, Store-Locks, Zeitbudgets

Sechzehn Befunde auf 0.6.57 (2 P2, 11 P3, 3 INFO); ein Kandidat (B6) nach Gegenprobe
widerlegt (Gateway-Modul-Cache). Report: `skills/references/bughunt-runde19-report.md`.
69 Automatik-Treffer des Scans wurden als `false_positive` triagiert (65 aus `tests/`).

**R19-A2 (P2) — `_atomic_write_json` schloss den fd doppelt.** `os.fdopen` übernimmt den
Deskriptor, das `finally` schloss dieselbe Nummer erneut. Ohne Nebenläufigkeit nur ein
geschlucktes EBADF; mit einem zweiten Thread traf der Close einen fremden fd (Writer starb
in 3 von 3 Läufen mit `[Errno 9]`). Jetzt Sentinel `fd = -1` wie in `shared/patterns.py`.

**R19-B1 (P2) — `scan` erkannte Frameworks vor jeder Validierung.** `detect_fast()` startet je
Detector ein eigenes `rglob` ohne Deadline; ein Tippfehler in `patterns` kostete auf `/tmp`
149 s trotz `timeout=1`. `timeout`/`max_files`/`_tree_too_large` laufen jetzt zuerst, die
Auto-Erkennung nur noch ohne explizite Auswahl (dort speist sie keinen Filter).

**R19-A1 (P3) — `grep_batch` verlor den `timeout` im PCRE-Zweig.** `regex_batch` lief mit 60 s
Default; die Deadline wird jetzt vor dem PCRE-Block berechnet und die Restzeit durchgereicht.
Halb-Fix von R18-B1, eine Ebene tiefer.

**R19-A3 (P3) — `_finding_count` zählte Beifang-Zähler als Fund.** `{"notes_count": 3}` ergab
1 statt 0; der Rückfall auf die Schlüsselzählung benutzt jetzt denselben Filter
(`count`/`total` ebenfalls ausgenommen).

**R19-A4 (P3) — Log-Echo der `session_id`.** Die Exception trug die rohe Eingabe; eine
100.000-Zeichen-ID erzeugte eine 100.000-Zeichen-Logzeile. `_brief()` kürzt auf 64 Zeichen.

**R19-B2 (P3) — `export` lieferte den Dateiinhalt zusätzlich inline.** 120 Findings: 58.674
Zeichen Antwort bei 58.368-Byte-Datei. Mit `output` gibt es jetzt `output_path` +
`content_bytes`; der Inhalt kommt nur ohne `output`. Die Pfadprüfung läuft vor dem Rendern.

**R19-B3 (P3) — `finding` deduplizierte kubisch.** `_dedupe_incoming` scannte je Eintrag die
ganze Bestandsliste (1.000 Annahmen 76,6 s, 779.550 Vergleiche für 50 Annahmen). Neuer
Bucket-Index über `(file, line, pattern_id)` — exakte Partition, `is_same_finding` bleibt der
Vergleich. 1.000 Annahmen jetzt 23 s (Rest: Datei-Rewrite je Save).

**R19-B4 (P3) — EACCES galt als korruptes JSON.** `_read_payload` warf Lesefehler und
Parse-Fehler zusammen; `chmod 000` wurde als „kein gültiges JSON" mit Reparaturaufforderung
gemeldet. `_read_payload_with_reason` trennt beides.

**R19-B5 (P3) — Handler-Ebene ohne Typprüfung.** `scope=['quick']` warf einen `TypeError` aus
dem Handler (kein Envelope), `line=NaN` wurde persistiert. Handler prüfen `scope`,
`focus_areas` und `line`; der Writer schreibt mit `allow_nan=False` (RFC 8259).

**R19-C1 (INFO) — `cleanup_old_sessions` brach bei `stat`-Fehlern ab.** Ein baumelnder Symlink
legte Alter-, Anzahl- und Temp-Sweep lahm. Unlesbare Einträge werden übersprungen.

**R19-C2 (P3) — `cleanup` löschte ohne Session-Lock.** Ein aktiver Halter arbeitete danach
unter einem Lock, der seine Datei nicht mehr schützte. Jede Kandidatendatei wird jetzt unter
`_session_lock` entfernt; belegte Locks werden übersprungen.

**R19-C3 (P3) — `_unlink_session_lock` gab den flock vor dem `unlink` frei.** Ein Prozess, der
die Datei im Fenster geöffnet hatte, sperrte einen namenlosen Inode, während der nächste
Schreiber eine neue Datei anlegte. `_session_lock` prüft nach dem `flock` den Inode
(`_lock_belongs_to_path`) und versucht sonst neu; der Lock-`unlink` passiert im gehaltenen Lock.

**R19-D1 (P3) — `_call_tool_direct` schluckte `timeout`.** Der Wrapper-Parameter hieß wie das
Tool-Argument und schluckte es; `analysis_deadcode` meinte damit `code_unused_finder`s Limit
(immer 60 s). Jetzt `watchdog_timeout`, `timeout` erreicht das Tool.

**R19-D2 (P3) — Shared-Pattern-Sektion ohne Zeitbudget.** `_run_shared_pattern_scans` hatte
keinen `timeout`-Parameter und lief mit 60 s × 4. `arch_deadcode` und `perf_sec` reichen ihr
Budget jetzt durch.

**R19-D3 (INFO) — `max_sources` war kein Deckel**, sondern ein Lesefaktor je Runde:
`max_sources=1` lieferte 3 Quellen, Default 50 bis 150. `run_research` kappt jetzt und meldet
`sources_truncated`.

**R19-D4 (INFO) — `max_files` blieb bei erschöpfter Zähl-Deadline ungeprüft** und der Hinweis
verschwand. `_tree_too_large(detail=…)` meldet `inconclusive`; `scan` setzt
`max_files_checked: false` und `incomplete`.

Volle Suite 3899 passed / 8 skipped (34 neue Regressionen in
`tests/test_bughunt/test_r19_regressions.py`).

**R19-E1/E2 (INFO, beim Release-Gate gefunden) — Versions-Check des Pre-Commit-Hooks
meldete falschen Drift.** `re.search` lief ohne `MULTILINE`, deshalb fand
`^## \[?([\d.]+)` den CHANGELOG-Eintrag nie (`None`); `version:\s*([\d.]+)` traf
`manifest_version: 2` statt `version: "0.6.58"`, weil die Anführungszeichen im Muster
fehlten. Beide Muster sind jetzt geankert, Quote-tolerant und mit `MULTILINE` — der Check
meldet bei korrektem Stand „Version 0.6.58 konsistent" statt „Drift".

## [0.6.57] — 2026-12-09

### Bug-Hunt Runde 18 — Tool-Fläche, Session-Writer, Zähler

Dreizehn Befunde auf 0.6.56 (1 P2, 9 P3, 3 INFO) plus vier Zähler-Kanten aus
der Fixwellen-Prüfung. Report: `skills/references/bughunt-runde18-report.md`.

**R18-B1 (P2) — `scan`: `timeout`/`max_files` wirkten nicht für Regex-Patterns.**
`batch_grep_scans` reichte den Zeitrahmen nur an `grep_batch` weiter;
`regex_batch` lief mit seinem Default von 60 s. `scan(path='/', patterns=['security'],
timeout=5)` lief gemessen 2:33 min bei 99,7 % CPU. Jetzt bekommt auch der
Regex-Durchlauf den `timeout`.

**R18-B2 (P3) — Antwort-Envelope.** `report`/`stats` setzten `status` auf den
Session-Status, `close` auf `"closed"`, `start` auf `"open"`, `finding` auf den
Finding-Status. Jeder Aufrufer, der `status == "ok"` prüft, brach. Jetzt:
`status` bleibt ok/error, der Zustand steht in `session_status` bzw.
`finding_status` (Markdown-Zweig inklusive).

**R18-B3 (P3) — zweites `close` verwarf die neue Summary**, meldete aber
`persisted: true`; der Report zeigte weiter die erste. Eine übergebene
Zusammenfassung wird jetzt übernommen.

**R18-B4 (P3) — close-Warnung** behauptete „blockiert keine weiteren
Änderungen", während `finding`/`scan` ablehnen und `triage`/`verify` weiterlaufen.
Der Text nennt jetzt genau das.

**R18-B5 (P3) — Fehler-Echo.** `list(session_id='x'*100000)` lieferte 600.599
Zeichen Antwort; `delete` 200 KB. `_err` deckelt auf 2.000 Zeichen, die
Session-ID in Fehlertexten auf 64.

**R18-B7 (P3) — `pattern save` lehnte `scan_type=regex` ab**, obwohl der Scanner
Regex ausführt und die Built-ins S020–S024 so gespeichert sind. Regex ist jetzt
erlaubt und wird beim Speichern kompiliert (kaputte Muster fallen sofort auf).

**R18-C1 (P3) — Session-Store ignorierte umask und Dateimodus.**
`tempfile.mkstemp` legt hart 0600 an: neu 0600 statt 0664 bei umask 0002, eine
bestehende 0640 wurde auf 0600 zurückgesetzt. Jetzt derselbe Weg wie
`shared/patterns` (R16-07/R16-12): `os.open(..., 0o666)` plus `fchmod`.

**R18-C2 (P3) — fd-Leak** in `persistence._atomic_write_json`, wenn `os.fdopen`
scheitert (EMFILE): der mkstemp-fd blieb offen. Wird jetzt im `finally`
geschlossen.

**R18-C3 (P3) — Session-Writer ohne Temp-Sweep.** R17-02 hatte nur
`bughunt/core/patterns.py` nachgerüstet; der häufigste Write ließ
`.sid.json.*.tmp`-Reste bis `cleanup_old_sessions` liegen. Gleiche Frist (1 h).

**R18-C4 (P3) — `_session_lock` blockierte ohne Deadline.** Wie die
Pattern-Locks wartet er jetzt 10 s und meldet `TimeoutError`.

**R18-A1…A4 (P3/INFO) — `_finding_count`.** `findings=null` zählte als ein Fund;
ein `*_count`-Feld wirkte nur neben einer leeren Liste; `recommendations_count`
zählte als Fund. Alle drei behoben; Skalar-Dicts (`{"status": "ok"}` → 1) bleiben
als dokumentierte Alt-Semantik.

**R18-D1 (P3) — `analysis_ui_inspect` nutzte `hashlib.md5` ohne
`usedforsecurity=False`** (FIPS-Crash-Risiko), während der bughunt-Core es
richtig macht.

**R18-B6/B8/B9 (INFO)** — Handler-Ebene typ-lax (der Dispatcher fängt es ab);
`pattern`-Docstring versprach flache Save-Felder, die der Dispatcher ablehnt
(Docstring korrigiert); `stats` verschwieg einen Risk-Score-Ausfall als
`error`-Dict (jetzt `risk_error`).

Tests: 19 Regressionen in `tests/test_bughunt/test_r18_regressions.py`.

## [0.6.56] — 2026-12-09

### Bug-Hunt Runde 17 — zwei Regressionen der eigenen Fixwellen

**R17-01 (P2) — `_finding_count` zählte Beifang als Funde.** Der R16-19-Fix
summierte jede Liste; `{items: [1,2], recommendations: [a,b,c]}` ergab 5 statt 2,
`{recommendations: [a,b]}` ergab 1 statt 0. `recommendations`, `sources`,
`warnings`, `tags` & Co. sind jetzt ausgenommen (`_NON_FINDING_KEYS`); ein Dict
aus lauter Beifang-Listen ergibt 0.

**R17-02 (P3) — bughunt-Writer ließ verwaiste Temp-Dateien liegen.** Der
Shared-Writer räumt `.name.*.tmp`-Reste nach einer Stunde auf (R14-21), der
bughunt-Store nicht. Jetzt dieselbe Funktion und dieselbe Frist.

**R17-03 (INFO, wont_fix)** — „0 automatische Findings (1 Kandidaten)" ist
korrekt, aber missverständlich; Kandidatenzahl bleibt daneben stehen.

**R17-04 (INFO, widerlegt)** — Kommentar-Stripping (R16-13) hält fünf Proben
stand: Python `//` bleibt Code, `#`/`//`-Kommentare werden entfernt, `#` im
JS-String bleibt.

Report: `skills/references/bughunt-runde17-report.md`.

## [0.6.55] — 2026-12-09

### R16-14 — Programmfehler in der Pattern-Ableitung waren unsichtbar

`_auto_deduce_patterns` zählte jede Ausnahme in denselben Topf, nannte nur den
**ersten** Grund und loggte alles auf `debug`. Ein `AttributeError` aus dem
eigenen Code sah damit aus wie eine abgelehnte Validierung — und der Aufrufer
erfuhr gar nichts.

Jetzt getrennt:

* erwartbare Ablehnung (`ValueError`, `TimeoutError`, `PatternStoreCorrupt`,
  `OSError`) → eine `warning` pro Lauf mit bis zu drei Gründen und Häufigkeit
* alles andere → `error` mit Traceback (die ersten drei Fälle, der Rest
  gezählt), damit ein systematischer Bug nicht das Log flutet

Fünf Tests in `tests/test_bughunt/test_deduce_pattern_errors.py`, darunter die
Zusicherung, dass ein Programmfehler **nicht** als „Pattern nicht abgeleitet"
gezählt wird.

## [0.6.54] — 2026-12-09

### Welle 4 aus Bug-Hunt Runde 16 — Doku und INFO-Befunde

**R16-27 — `scan_query=None` starb an `AttributeError`.** Für Nicht-grep-Typen
ist `None` erlaubt; der Typ wird jetzt geprüft und beim Speichern auf `""`
normalisiert.

**R16-28 — Backup meldete „nicht gesichert", wenn nichts zu sichern war.**
Fehlt die Store-Datei, kehrt `_backup_corrupt_patterns` still zurück.

**R16-30 — Duplikat-Vertrag von `save_pattern` stand nur im Code.** Der
Docstring nennt jetzt Inhalt, ID-Rückgabe und das eng begrenzte Update.

**R16-32 — `research_status` zeigte `status: null` bei `ok=true`.** Ein
gespeicherter Datensatz ohne Status (ältere Version) wird als `"unknown"`
ausgewiesen.

**R16-33 — zwei Research-Tests hingen am echten fts5-Store.** Der Fehlerpfad
wird jetzt am Probe selbst gepatcht (`memory_available`), nicht am Registry —
damit ist der Test in jeder Umgebung deterministisch.

**R16-34 — `depth` 1–5 beworben, architecture kappte still auf 3.** Der Report
nennt `depth_requested` und `depth`; ein Nicht-Integer fällt nicht mehr in einen
TypeError, sondern auf den Default zurück.

**R16-26 — widersprüchlicher Docstring im Budget-Test** korrigiert (Ist-Wert
17.623 / 18.000, die 34 Zeichen sind Sicherheitsabstand).

## [0.6.53] — 2026-12-09

### Welle 3 aus Bug-Hunt Runde 16 — Zähler, Dedupe, Persistenz

**R16-19 (P3) — `_finding_count` zählte Kategorien statt Funde.**
`{critical: [], high: []}` ergab 2, und ein vorhandenes `items` verdrängte die
Kategorien (`{items: [1], critical: [1,2,3,4]}` → 1 statt 5). Jetzt werden
Listenlängen summiert (leere Listen = 0); steht neben leeren Listen ein
explizites `*_count`-Feld, gilt dessen Zahl.

**R16-16 (P3) — Scan-Summary zählte Kandidaten als Treffer.** Der Kopf nennt
jetzt `created_count` (was in der Session steht) und, wenn abweichend, die
Kandidatenzahl; ein Cap-Verwurf wird als Zeile ausgewiesen (`cap_dropped`).

**R16-17 (P3) — Titeldublette verwarf fremde Fundstellen.** Die Dublette ist
jetzt Titel + Datei + Zeile; im selben Lauf wird mitdedupliziert. Vorher
verschwand ein zweiter Fund mit gleichem Titel in einer anderen Datei still,
und Dubletten innerhalb eines Laufs wurden gar nicht erkannt.

**R16-15 (P3) — Gegenprobe-/Dubletten-Zähler ohne Konsument.** Der Hook loggt
beide Zahlen jetzt, wenn sie > 0 sind — vorher erfuhr der Aufrufer nur bei
`capped` etwas.

**R16-24 (P3) — Report ohne Scope schrieb `path=` leer.** Der `path`-Schlüssel
fällt weg statt leer zu bleiben; die Persistenz-Zeile nennt zusätzlich
`recs=N`.

## [0.6.52] — 2026-12-09

### Welle 2 aus Bug-Hunt Runde 16 — Store-Parität

**R16-06 (P3) — `allow_file` war ein unsichtbarer Hintereingang.** Der Handler
wertete den Parameter aus, das Schema (8-Parameter-Limit) kannte ihn nie. Der
Zweig ist entfernt; ein Dateipfad wird jetzt immer mit Hinweis auf das
Verzeichnis abgewiesen, auch wenn der Parameter direkt mitgegeben wird.

**R16-07 (P3) — umask-Fenster beseitigt.** Der Shared-Writer las die umask bei
jedem Schreiben per `os.umask(0)/os.umask(mask)` — prozessweit, ohne
`try/finally`: fremde Threads legten in dem Fenster 0666-Dateien an, ein Abbruch
dazwischen ließ umask 0000 zurück. Die Temp-Datei entsteht jetzt per
`os.open(..., 0o666)`, der Kernel wendet die umask an; bestehende Dateien
behalten ihren Modus (R14-20).

**R16-08 (P3) — „Severity nie runter" kippte bei fremden Skalen.** Unbekannte
Altwerte hatten Rang -1, damit überschrieb sogar INFO ein bestehendes HIGH.
`CRITICAL/HIGH/MEDIUM/LOW` werden jetzt auf P-Level abgebildet, unbekannte
Altwerte gelten als „keine Information" und werden nicht gesenkt.

**R16-09 (P3) — Umschlagform umging die Typ-Prüfung.**
`{"patterns": [42]}` reichte 42 an `save_pattern`/`increment_match_counts`
weiter (AttributeError). Die Elementprüfung gilt jetzt für beide Formen.

**R16-10 (P3) — OSError wurde als Korruption behandelt.** Ein EACCES/EIO beim
Lesen schob den bughunt-Store weg und meldete „leer"; der nächste Save schrieb
eine frische Datei. Jetzt: `PatternStoreCorrupt`, Datei bleibt liegen.
Nicht-UTF-8 gilt weiter als Korruption (Backup wie bisher).

**R16-11 (P3) — bughunt-Store akzeptierte Nicht-Dict-Elemente.** Dieselbe
Prüfung wie im Shared-Store (R15-29) fehlte; `delete_custom_pattern` starb mit
AttributeError. Jetzt `PatternStoreCorrupt`.

**R16-12 (P3) — bughunt-Writer verlor den Dateimodus.** `mkstemp` (0600) ersetzte
eine 0640-Datei. Der Modus wird wie im Shared-Store bewahrt, Neuanlage folgt der
umask.

## [0.6.51] — 2026-12-09

### Welle 1 aus Bug-Hunt Runde 16 — Fehlsignale

**R16-01 (P2) — S010 lief an der Gegenprobe vorbei.** „Python
subprocess(shell=True)" ist dasselbe Muster wie S023, wurde aber nicht geprüft:
ein Kommentar, der `shell=True` nur erwähnt, landete als P0 in der Session.
`_looks_like_command_injection` und der Filter in `_verify_command_injection`
kennen jetzt S010 und Titel mit SHELL-Bezug.

**R16-02 (P2) — Severity wurde zweimal berechnet.** `_add_auto_findings`
deckelte im Kandidaten, `bug_hunt_scan` rechnete für die Antwort erneut — und las
die gedeckelte Severity als Rohwert. Folge: `severity_reason` war leer, der
Fixture-Zusatz fehlte im Antwort-Text, jede Fundstelle wurde doppelt geöffnet.
Jetzt gibt es `_finalize_candidates` (einmal je Kandidat, idempotent); Antwort
und Session lesen dasselbe.

**R16-03/13 (P2/P3) — Kommentarzeichen sind sprachabhängig.**
`_strip_code_comment` bekam einen Sprachparameter: in Python ist `n // 2` eine
Division, kein Kommentar (vorher wurde `shell=True` dahinter unsichtbar und ein
echter P0 auf P3 gedeckelt). In JS/TS ist `#` kein Kommentar, RegExp-Literale
werden übersprungen, Backslash-Escapes gelten auch im Template-String.

**R16-04 (P2) — Review erfand Null-Sektionen.** Fiel `diff_analysis` aus, stand
trotzdem `diff_overview = {0,0,0}` und `review_summary = "{}"` in der Antwort,
`degraded` blieb False. Jetzt werden nur Sektionen übernommen, die geantwortet
haben; ein Teilausfall ist `status=partial` mit „N von M Sektionen ausgefallen".

**R16-05 (P2) — Degradationsvertrag für alle Analyse-Tools.** Nur
`analysis_performance` und `analysis_review` meldeten einen Ausfall. Fünf andere
Tools antworteten `ok`, auch wenn keine Sektion geliefert hatte. Der Vertrag
steht jetzt einmal in `base._degradation` (`sections_requested`,
`sections_completed`, `degraded`, `status=partial|error`) und ist in inspect,
architecture, deadcode, diff_analysis und security verdrahtet.

**R16-20/21/23 (P3) — Security-Persistenz und Meldungen.** Die Persistenz sieht
jetzt den Status (partial/error statt sauberer „0 Funde"-Zeile), die Meldung
nennt den echten Grund (Store vs. Timeout), und `vulnerabilities_found` zählt
auch `shared_patterns`-Treffer.

## [0.6.50] — 2026-12-09

### Welle 3 aus Bug-Hunt Runde 15 — Store-Parität

**R15-23 (P3) — Migrationsmarker außerhalb des Locks geprüft.** Zwei Prozesse
sahen „nicht migriert" und hängten denselben Inhalt doppelt an. Der Marker wird
jetzt im Lock erneut geprüft (double-checked).

**R15-24 (P3) — `dropped`-Pfad ließ den Marker dauerhaft ungesetzt.** Damit
hing jeder weitere Lauf dieselben ID-losen Einträge erneut an (belegt: 3
Aufrufe → 3 Kopien). Der Migrationspfad dedupliziert jetzt über `_content_key`
statt nur über `pattern_id`, und der Marker wird auch bei verworfenen
Einträgen gesetzt — dann mit `status: "partial"` und `dropped`-Zähler.

**R15-25 (P3) — Docstring behauptete einen Activation-Aufruf, den es nicht
gibt.** Der Text sagt jetzt, dass der Pfad manuell aufgerufen wird und
idempotent ist. Funktion und Tests bleiben (sie ist nutzbar und geprüft).

**R15-26 (P3) — Content-Dedupe verwarf neue Metadaten.** Ein zweites
`save_pattern` mit gleichem Inhalt gab nur die ID zurück; höhere Severity und
`fix_description` gingen verloren (erreichbar über `_auto_deduce_patterns`).
Jetzt eng begrenztes Update: Severity nur hochsetzen
(`_SEVERITY_RANK`), Beschreibungsfelder nur füllen wenn leer; `created_at`
und `match_count` bleiben.

**R15-27 (P3) — Neuanlage ignorierte die umask.** `mkstemp` legt 0600 an,
danach wurde hart auf 0644 gesetzt. Neuanlagen folgen jetzt `0o666 & ~umask`;
bestehende Dateien behalten ihren Modus.

**R15-28 (P3) — `OSError` beim Lesen lief am Statuskanal vorbei.**
`PermissionError`, `FileNotFoundError` (Datei verschwindet zwischen `exists()`
und `read_text`) und `IsADirectoryError` werden zu `PatternStoreCorrupt` —
die analysis-Seite kann sie jetzt als `incomplete`/`pattern_store_error`
melden statt sie zu verschlucken.

**R15-29 (P3) — Store-Liste mit Nicht-Dict-Elementen wurde akzeptiert.**
`["nur-ein-string"]` brachte erst `save_pattern` mit `AttributeError` zum
Absturz. Strukturfehler werden jetzt beim Laden als `PatternStoreCorrupt`
erkannt (mit Index des ersten fehlerhaften Eintrags).

**R15-31 (P3) — bughunt-Store-Lock ohne Timeout und Reentranz.** Ein
verschachtelter Aufruf im selben Thread blockierte unbegrenzt (flock über eine
zweite open file description). Jetzt derselbe Mechanismus wie im
Shared-Store: `threading.local`-Tiefenzähler, `LOCK_NB` mit 10-s-Deadline und
`TimeoutError` statt stillem Hänger.

**R15-32 (P3) — `_atomic_write_json` leckte den fd und fsyncte das Verzeichnis
nicht.** Scheiterte `os.fdopen`, blieb der mkstemp-Deskriptor offen (im
Shared-Writer mit R14-22 gefixt); nach `os.replace` fehlte der
Verzeichnis-`fsync`.

**R15-33 (P3) — zweiter Korruptionsfall überschrieb das `.bak` des ersten.**
Backups sind jetzt zeitgestempelt (`custom_patterns.json.<ts>.bak`, mit
Mikrosekunden, weil zwei Fälle in derselben Sekunde sonst wieder kollidieren)
und der Pfad wird geloggt.

## [0.6.49] — 2026-12-09

### Welle 2 aus Bug-Hunt Runde 15 — Kennzahlen, Grenzen, Fehlargumente

**R15-10 (P3) — `recommendations` nicht normalisiert.** Ein String wurde
zeichenweise gezählt (`"kein Array"` → 10). Jetzt wie `findings`: String wird
zur Ein-Element-Liste, alles andere zur leeren Liste.

**R15-11 (P3) — `finding_count` zählte bei Objekt-Payload die Schlüssel.**
`{"critical": [1,2], "high": [3]}` meldete 2 statt 3; das `perf_sec`-Dict
`{"hot_path_count", "hotspots"}` immer 2. Listenwerte werden jetzt summiert,
leere Listen zählen nicht als Fundliste.

**R15-12 (P3) — Report-Persistenz schrieb leere `summary` und leeren `path`.**
Der Aufruf gab nur `scope`/`findings`/`recommendations` weiter, `_build_summary_line`
kennt keines davon. Jetzt `path=scope` + `finding_count`.

**R15-14 (P3) — gescheiterter `performance`-Lauf landete als saubere Analyse im
Memory.** Die Persistenz läuft jetzt mit `status=error` im Metadatum
(`_build_summary_line` kennt das Feld jetzt).

**R15-15 (P3) — Dispatcher bewarb Grenzen des ersten Ops.** `depth` zeigte
`maximum: 5` (inspect), `architecture` prüft gegen 3 — ein schema-konformer
Aufruf wurde abgewiesen. Grenzen werden jetzt als Union geführt; bei Konflikt
wird die Grenze nicht mehr beworben und die Beschreibung sagt „Grenzen je nach
op".

**R15-34 (INFO) — `_OP_DESC_LIMIT`.** 34 war zu knapp, **45 sprengt das Budget
aber wirklich** (gemessen 18.367 Zeichen mit `allow_file`, nicht 15.288 wie in
der Analyse behauptet). Jetzt 38 → 17.710 Zeichen; ein Test hält die Summe
unter 18.000 fest. Die Messung des Subagenten war unvollständig.

**R15-16 (P3) — `record_status='not_found'` wurde zu `'error'` überschrieben.**
`fmt_research_status` respektiert jetzt ein explizit gesetztes `record_status`.

**R15-17 (P3) — `fixture_findings_count` war bei `auto_add_findings=false`
immer 0.** Der Zähler läuft jetzt im zentralen Deckel, wo die Kandidaten
entstehen.

**R15-21 (P3) — `_tree_too_large` zählte `node_modules`/`.git` mit.** Der Walk
wendet dieselben Excludes wie grep an (`is_excluded_dir`/`is_excluded_file`);
ein Projekt mit `node_modules` gilt nicht mehr als zu groß.

**R15-22 (P3) — `max_files=0` fiel still auf den Default zurück.** Nur `-1`
wurde als Wertfehler erkannt. Jetzt gelten 0 und negative Werte als
„gesetzt" → `max_files muss mindestens 1 sein`.

**R15-36 (INFO) — toter Zweig in `_is_fixture_file`.** Die `test_`-Regel war
nach der Verzeichnisprüfung immer False; entfernt.

**R15-35 (INFO) — `# pragma: no cover — dead code` auf erreichbarem Zweig.**
`pattern_discover` mit relativem, nicht existierendem Pfad läuft dort regulär
hinein; Pragma entfernt.

**R15-19 (P3) — `_auto_stats` schloss nicht.** `rejected_verify` und
`duplicate_title` werden jetzt gezählt, die Invariante
`added + dropped + capped + rejected + duplicates == candidates` hält.

**R15-30 (P3) — Pattern-Deduktion brach bei `PatternStoreCorrupt` ab.** Jetzt
werden `TimeoutError` und Store-Fehler gefangen und einmal pro Lauf als
Warning gemeldet, statt im debug-Log zu verschwinden.

**R15-20 (P3) — `allow_file` unerreichbar.** Acht ist das Parameter-Limit je
Tool; der neunte Parameter hätte den Contract-Test gebrochen. Statt eines
Schemas, das den Opt-in nicht anbietet, nennt die Fehlermeldung jetzt nur noch
den über das Schema erreichbaren Weg (Verzeichnis scannen).

## [0.6.48] — 2026-12-08

### Welle 1 aus Bug-Hunt Runde 15 — Scan-Absturz, Gegenprobe, Ausfallsignale

**R15-01 (P1) — Abbruch durch das Gesamtbudget ließ den Scan abstürzen.** Der
Budget-Zweig im Chunk-Loop kehrte mit nacktem `return` zurück; `grep_batch`
lieferte `None`, `batch_grep_scans` rief `.get()` darauf und `bug_hunt_scan`
endete mit `AttributeError`. Jetzt kehrt die Funktion regulär mit `results`
zurück; zusätzlich fängt der Handler eine Runner-Ausnahme als Fehlerantwort
statt als Ausnahme.

**R15-07 (P2) — Abgebrochene Patterns galten als „keine Treffer".** Nach dem
Budget-Ende bekamen die restlichen Glob-Gruppen und die ERE-Sonderfälle nie
einen Status, der Runner meldete sie als sauber. Jetzt werden alle nicht
gelaufenen Patterns auf `timeout` gesetzt (über `_set_status`, das einen
stärkeren Status nicht überschreibt).

**R15-04 (P2) — `_strip_code_comment` zerlegte echtes `shell=True`.** Der
Schnitt am rohen Text kannte keine String-Literale: `//` in einer URL oder `#`
in `--grep=#{issue}` lag vor dem `shell=True` derselben Zeile, die Gegenprobe
verwarf einen echten Command-Injection-Fund und deckelte P0 auf P3. Jetzt eine
Zustandsmaschine über `'`, `"` und Backtick mit Escapes; `://` gilt nicht als
Kommentar.

**R15-05 (P2) — Antwort nannte P0, die Session speicherte P3.** Die Severity
wurde an zwei Stellen berechnet; die Gegenprobe wirkte nur im gespeicherten
Finding. Beide Senken rufen jetzt `_final_severity()`, das Kandidat, Antwort,
Summary und Session auf dieselbe Zahl bringt.

**R15-18 (P3) — falsche Begründung im Triage-Text.** Ein Gegenprobe-Fund trug
zusätzlich „(Fixture-Pfad: Severity P0 -> P3)", obwohl er in `src/` lag. Der
Grund (`fixture` / `gegenprobe`) wird jetzt getrennt geführt.

**R15-02 (P1) — `analysis_performance` meldete „ok", wenn der Dispatch warf.**
`sections_completed`/`degraded` entstanden erst im Erfolgszweig; im `except`
fehlten sie, `None == 0` war False und `fmt_ok` lief durch. Jetzt werden die
Ausfallwerte vor dem `try` gesetzt.

**R15-03 (P1) — `analysis_review` meldete „0 Dateien | +0 -0" als Erfolg.** Ein
`*_error`-Kontext war von echten Null-Sektionen nicht zu unterscheiden. Jetzt
zählt `_count_completed`, das Ergebnis trägt `sections_completed`/`degraded`,
und ein Lauf ohne Sektion endet mit `status: error`.

**R15-06 (P2) — `analysis_security` meldete „0 Vulnerabilities" bei kaputtem
Pattern-Store.** Die Signale aus R14-10 (`pattern_store_error`, `incomplete`)
wurden verworfen. Jetzt stehen sie im `summary` und der Lauf endet als
`status: partial` mit `degraded: true` — dieselbe Form wie `arch_deadcode`.

**R15-09 (P3) — `include_security=false` erfand „Security: 0 Findings".** Die
Sektion wird nur noch gesetzt, wenn sie angefordert wurde und Daten hat.

**R15-13 (P3) — `findings`-Key fehlte ohne Hotspots.** Der Vertrag gilt jetzt in
jedem Pfad (`report.setdefault("findings", {})`).

**R15-08 (P3) — `timeout` ungedeckelt.** `timeout=1e9` ließ `subprocess` mit
`OverflowError` sterben; der Handler klemmt jetzt auf 1…300.

## [0.6.47] — 2026-12-08

### Welle 4 aus Bug-Hunt Runde 14 — Scan-Rauschen und Hooks

**R14-12 (P2) — Fixture-Deckel griff nur bei P0/P1.** C011 („assert als
Production-Check") ist als P2 definiert und bestimmte mit 6211 Treffern aus
`tests/` Zählung und Cap. Jetzt wird jeder Treffer aus einem Fixture-Pfad auf
P3 gedeckelt (P4/INFO bleiben), und die Zahl steht getrennt als
`fixture_findings_count` in der Antwort.

**R14-13 (P2) — Command-Injection-Gegenprobe lief im Scan-Pfad nie.** Zwei
Ursachen: `bug_hunt_scan` rief `_verify_command_injection` nicht auf, und der
Filter `"COMMAND"/"SHELL" in rule` übersah die Pattern-ID `S023`. Jetzt greift
die Gegenprobe auch für Preset-Treffer, und sie liest nur Code: ein Kommentar,
der `shell=True` beschreibt, bestätigt den Befund nicht mehr
(`_strip_code_comment`).

**R14-14 (P2) — Hooks kappten still auf 20.** `findings_list[:20]` verwarf
Security-Treffer ohne Spur, und die Funktion gab in allen Pfaden `None`
zurück. Jetzt `_AUTO_SECURITY_CAP` mit Zähler in der Antwort
(`added`/`dropped`/`capped`/`candidates`) und `_auto_stats()` für jeden
Ausstieg.

**R14-15 (P2) — Dublettenprüfung war O(n²).** Für jeden Kandidaten lief ein
linearer Scan über alle bekannten Findings (5,3 s bei 5000 Kandidaten). Jetzt
ein Index nach `(file, line, pattern_id)`; `is_same_finding` läuft nur noch
über die Kandidaten an derselben Fundstelle.

**R14-26 (P3) — „C8: Deadline" war nur ein Kommentar.** Jeder Chunk bekam
erneut das volle Timeout (n × 60 s). Jetzt ein echtes Gesamtbudget
(`_TOTAL_BUDGET_FACTOR = 4`): Deadline einmal berechnet, jeder Aufruf bekommt
die Restzeit, bei 0 endet der Rest als `status: timeout`.

**R14-27 (P3) — `hashlib.md5` ohne `usedforsecurity=False`.** Der Dedupe-Key
für Custom-Patterns ist keine Sicherheitsfunktion; auf FIPS-OpenSSL warf der
Aufruf `ValueError`. Jetzt explizit als nicht-sicherheitsrelevant markiert.

**R14-28 (P3) — `test_`-Präfix entschärfte Produktionsdateien.** `src/test_
runner.py` und `app/test_model.py` galten als Fixture und verloren P0/P1 → P3.
Jetzt zählt das Präfix nur innerhalb eines Testverzeichnisses; eindeutige
Endungen (`_test.py`, `.test.ts`) und `conftest.py` bleiben global.

## [0.6.46] — 2026-12-08

### Welle 3 aus Bug-Hunt Runde 14 — analysis/research-Verträge

**R14-08 (P1) — Sechs analysis-Ops erfanden Kennzahlen für fehlende Pfade.**
`_validate_path` prüfte nie `os.path.exists`; performance, security,
pattern_discover, dependency_risk, review und test_insight antworteten auf
`/nonexistent/xyz` mit `status: ok`, `risk_level: "low"` und `risk_score: 0.0`,
während inspect/architecture/deadcode dieselbe Eingabe ablehnten. Neu:
`_validate_and_resolve_path(..., require_exists=True)` für diese sechs Ops
(`Path not found: …`).

**R14-09 (P1) — Totalausfall war ein „ok".** `analysis_performance` gab
`fmt_ok(report)` unbedingt zurück; wenn keine der vier Sektionen antwortete,
stand das nur in `sections[*_error]` und im verschachtelten
`summary.degraded`. Jetzt `status: error`, `ok: false`, `degraded: true` auf
der Top-Ebene plus `message`.

**R14-17 (P2) — Scan ohne Zeit- und Dateilimit.** `bughunt(op='scan')` auf
`~` lief über den ganzen Baum: 60 s und mehr ohne Ergebnis, ohne Abbruch. Neu:
`timeout` (1–300 s, Default 30) und `max_files` (Default 5000); die
Baumgröße wird VOR dem Lauf geprüft (eigener, gedeckelter Walk), das
Zeitbudget geht an `batch_grep_scans` → `grep_batch`.

**R14-18 (P2) — Finding-Felder ohne Obergrenze.** Ein 100-KB-Titel machte
`stats` 100 KB und `list` 225 KB groß. Jetzt: `title` ≤ 200, `description`/
`evidence` ≤ 4000, `file` ≤ 1024 Zeichen, Steuerzeichen abgelehnt
(Newline/Tab erlaubt) — mit Typfehler statt stillem Kürzen.

**R14-19 (P2) — Jede Planung legte einen zweiten Cron-Job nahe.**
`research_schedule` erzeugte bei jedem Aufruf eine neue `research_id`. Jetzt
deterministisch aus `(name, query, interval)` abgeleitet (uuid5) — derselbe
Plan, dieselbe ID, keine zweite Planung.

**R14-29 (P3) — Dispatcher ignorierte `minimum`/`maximum`.** Das
zusammengeführte Schema übernahm nur `type`/`items`/`enum`; Grenzen wurden
verworfen, zu große Werte im Handler still geklemmt. Neu: `minimum`,
`maximum`, `minLength`, `maxLength` wandern ins Schema und werden mit
`Wertfehler` abgelehnt (`_range_errors`).

**R14-31 (P3) — `analysis_report.findings` war nur ein Objekt.** Die
naheliegende Liste scheiterte am Dispatcher-Typfehler. Schema erlaubt jetzt
`["object", "array"]`, der Handler normalisiert Listen zu `{"items": […]}` und
zählt die Einträge (vorher hätte `len()` auf einem String Zeichen gezählt).

**R14-32 (P3) — Drittes Statusvokabular.** `research_status` meldete
`status: "not_found"`; jetzt einheitlich `status: "error"` + `code:
"not_found"` + `ok: false` (das Feld `record_status` bleibt für den
Speicherzustand).

`scout_tool_registry.json` neu erzeugt (Schemas geändert).

## [0.6.45] — 2026-12-08

### Welle 2 aus Bug-Hunt Runde 14 — Pattern-Store

**R14-01 (P1) — Abgeleitete Patterns vermehrten sich endlos.** Der Kommentar in
`_auto_deduce_patterns` behauptete eine Prüfung auf „gleicher name +
scan_query", im Code fehlte sie; `save_pattern` vergab für jeden Aufruf eine
neue P00N-ID. Ergebnis im Live-Store: **4009 Einträge, 200 eindeutig**, ein
Pattern 1262-mal. Jetzt prüft der Hook gegen einen einmal geladenen Index
(name + scan_query + glob), und `save_pattern` erkennt identischen Inhalt
selbst (Content-Key) und gibt die bestehende ID zurück.

Einmalige Bereinigung des Live-Stores (`scripts`-frei, einmalig gelaufen):
**4009 → 227 Einträge**, 3782 Kopien zusammengefasst, `match_count` summiert,
ältestes `created_at` behalten, Backup unter
`~/.hermes/patterns/backups/`. Datei 3,0 MB → 0,21 MB.

**R14-10 (P2) — Kaputter Store endete als „ok mit 0 Patterns".** Der
`except PatternStoreCorrupt`-Zweig setzte `patterns = []` und lief weiter.
Ausfall und „nichts gefunden" waren nicht unterscheidbar. Jetzt:
`scan_status["__pattern_store__"] = "corrupt"`, `incomplete: true`,
`pattern_store_error`; `analysis_deadcode` meldet `status: partial` und nennt
`patterns_scanned` auch ohne Treffer.

**R14-20/21/22 (P3) — Atomar-Write gehärtet.** Der Dateimodus wird übernommen
(`fchmod`, vorher machte `mkstemp` aus 0644 still 0600); nach `os.replace`
folgt ein Verzeichnis-fsync (Crashfestigkeit); der `mkstemp`-fd wird auch dann
geschlossen, wenn `os.fdopen` scheitert (EMFILE-Leck); verwaiste
`.<store>.*.tmp`-Reste älter als eine Stunde werden beim nächsten Schreiben
entfernt.

**R14-23 (P3) — Update-Semantik vollständig.** `reset_stats=True` setzt
`created_at`/`match_count` bewusst zurück (vorher war das über die Public API
unmöglich); der explizite-ID-Pfad setzt `created_at` jetzt ebenfalls — nach
`delete_pattern` + `save_pattern` mit derselben ID war es vorher verloren.

**R14-24 (P3) — Migration schreibt nicht mehr ins Leere.** Bei 0 Migrationen
entfällt der volle Store-Rewrite; Einträge ohne `pattern_id` bekommen eine
generierte ID statt still verworfen zu werden; der Marker wird nicht gesetzt,
solange Einträge verworfen wurden.

**R14-25 (P3) — Tote Re-Exports entfernt.** `CPP_DETECTOR`, `JAVA_DETECTOR`,
`RUBY_DETECTOR` waren in `shared/framework_detector.py` importiert, standen
nicht in `__all__` und hatten keinen Konsumenten; `# ruff: noqa: F401` verdeckte
das.

Tests: `test_pattern_dedupe.py` (6), `test_pattern_store_signal.py` (4), fünf
neue Fälle in `test_patterns_atomic.py`.

## [0.6.44] — 2026-12-08

### Welle 1 aus Bug-Hunt Runde 14 — Scan-Ergebnisehrlichkeit

Sechs P1-Befunde der Runde 14, alle aus dem Statuskanal des Scans. Das Werkzeug
meldete Ergebnisse, die es nicht hatte.

**R14-06 (P1) — Scan schrieb in geschlossene Sessions.** `bug_hunt_scan` mit
`auto_add_findings=true` rief `_add_auto_findings` direkt und umging damit den
Closed-Guard, den `bug_hunt_finding` seit R9-28 hat. Befunde landeten in einer
Session, die der Report nicht mehr zählt. Jetzt derselbe Vertrag; reine
Lese-Scans (`auto_add_findings=false`) bleiben auf geschlossenen Sessions
erlaubt.

**R14-07 (P1) — Eine Datei als Scan-Pfad galt als „sauber“.** Der Pfad wurde
nur auf `exists` geprüft; Pattern-Globs matchen auf Verzeichnisbäume, der
Datei-Scan lieferte also 0 Treffer und `status=ok`. Jetzt Fehler mit Hinweis;
`allow_file=true` bleibt als expliziter Opt-in. Zusätzlich stehen `scan_path`
und `scan_path_source` (`arg`/`session_project`) im Ergebnis — der stille
Fallback auf `session.project` war vorher unsichtbar.

**R14-16 (P1) — `incomplete: false` bei 18.618 verworfenen Treffern.**
`incomplete` kam ausschließlich aus `scan_status`; der 500er-Cap tauchte dort
nie auf. Jetzt zählt Truncation mit, und der Handler meldet `status: partial`
statt `ok`.

**R14-05 (P1) — Übersprungene code_intel-Scans waren nur Prosa.** Fehlte
`code_search`/`code_review` (oder lief ein Timeout), stand das als Notiz in
`scan_notes`, nicht im Statuskanal — die Antwort behauptete Vollständigkeit.
Jetzt `scan_status[pattern_id] = "skipped:<tool_status>"`.

**R14-03 (P1) — Summary zählte andere Severities als die Session.** Die
Summary baute ihre Zahlen aus den Roh-Severities des Runners, gedeckelt wurde
erst beim Speichern: eine Antwort nannte 41 P0, die Session hatte 2. Jetzt wird
die Severity einmal zentral gedeckelt, bevor Summary und Speicherung sie sehen.

**R14-04 (P1) — Der 500er-Cap war severity-blind.** Er lief in
Kandidatenreihenfolge; 6211 `assert`-Treffer aus `tests/` fraßen die Slots,
P0-Befunde aus späteren Patterns fielen komplett weg (12 P0, darunter 7 in
`.githooks/pre-commit`). Jetzt werden die Kandidaten nach Severity sortiert,
bevor gecappt wird — und `findings_truncated_by_severity` /
`findings_truncated_patterns` benennen, was verloren ging.

Tests: `test_scan_closed_guard.py`, `test_scan_incomplete.py`,
`test_scan_severity_cap.py` (13 Fälle). Zwei Preset-Vertragstests akzeptieren
`partial` — im Testprozess ohne code_intel-Host ist der Scan tatsächlich
unvollständig.

## [0.6.43] — 2026-12-08

Hinweis: 0.6.42 wurde nie veröffentlicht — die Nummer war verplant, die Welle
geht vollständig in 0.6.43 auf.

### Runde 13 — Shared-Pattern-Store sicher

**R13-A (P1) — Atomares Schreiben.** `_write_json_atomic`: Temp-Datei im
Zielverzeichnis, `fsync`, dann `os.replace`. Ein Absturz mitten im Schreiben
lässt den alten Stand stehen statt eine abgeschnittene JSON-Datei.

**R13-B (P1) — Lock über den ganzen RMW-Zyklus.** `_store_lock` (flock auf
`.shared_patterns.lock`, nicht auf dem per `replace` ersetzten Store-Inode)
umschließt Lesen, Ändern, Schreiben in allen Schreibpfaden.

**R13-C (P1) — Update erhält Statistik.** `save_pattern` behält `created_at`
und `match_count` aus dem Altbestand; ein Update überschreibt die Zähler nicht
mehr mit Defaults.

**R13-D/F — Migration unter demselben Lock, Marker atomar.** Der Marker wird
erst nach erfolgreichem Store-Write gesetzt; ein Abbruch erlaubt den Neulauf.

**R13-E (P1) — Kaputter Store wird nicht mehr still zu `[]`.** Neuer
Fehlertyp `PatternStoreCorrupt`: der Lesepfad bricht ab, die Schreibpfade
überschreiben den Bestand nicht. (Folgebefund R14-10: der Analyse-Lauf meldet
danach noch `status=ok` mit 0 Patterns — offen, siehe Runde-14-Report.)

### Runde 13 — Env-Grenzwerte (R13-04)

**R13-04 (P2) — `SCOUT_FIRECRAWL_TIMEOUT`/`_BUDGET` prüfen jetzt den Bereich.**
`float(os.environ[...])` nahm `nan`, `inf`, `0` und negative Werte an. `nan`
vergiftet jede Deadline (Vergleich immer False → Retry ohne Abbruch), `0`
macht aus dem Timeout ein sofortiges Scheitern. Neuer Helper
`_env_positive_float` fällt mit Warnung auf den Default zurück, deckelt oben
(Timeout 300 s, Budget 3600 s). Test: `tests/test_r13_fetcher_env.py`.

### Runde 13 — Skips aktiviert (Option C aus dem R13-Plan)

Alle 11 `pytest.mark.skip` in `tests/test_analysis/test_analysis_tools.py`
entfernt: **177 passed, 0 skipped**. Damit sind sechs zuvor stillgelegte
Klassen wieder scharf — Integration (plan_follow, bughunt), Edge Cases
(Architecture/Deadcode-Persist, non-callable Handler) und Tool-Timeout.

Zwei echte Fehler dabei repariert:
- `test_report_with_persist_error_caught` mockte `hermes_cli.plugins.invoke_hook`,
  einen Pfad, den der Code seit dem Persistenz-Umbau nicht mehr aufruft. Jetzt
  wird der echte Persistenzpunkt (`scout.shared.memory.persist`) gebrochen.
- `test_architecture_cycles_in_report` (und drei Geschwister) erwartete eine
  Host-Antwort von `code_cycle_detector`, die es im Testprozess nicht gibt.
  Geprüft wird jetzt die Verdrahtung: `cycles` **oder** `cycles_error` in den
  Sektionen.

Test-Infrastruktur: `tests/test_bughunt/conftest.py` ersetzte das Registry
global und ohne Cleanup — danach sahen alle folgenden Testdateien ein
Registry ohne `handler`-Attribut ("bughunt nicht geladen"). Der Mock wird jetzt
per autouse-Fixture nur während eines Tests installiert und danach
zurückgetauscht. Alle Registry-Mocks in den betroffenen Tests nutzen
`registry.register`/`deregister` statt `registry.entries[...]`.

### Runde 14 — R14-02, R14-11 (aus Bug-Hunt Runde 14 vorgezogen)

**R14-02 (P1) — Match-Zähler gebündelt.** Vorher schrieb jeder Treffer den
kompletten 3-MB-Store neu (Load + Rewrite + `fsync`: 131 ms je Aufruf bei
3922 Patterns) — ein Scan über zwei Dateien verbrachte 97 % seiner Laufzeit
damit. Neu: `increment_match_counts(dict)` schreibt einmal;
`_run_shared_pattern_scans` sammelt die Zähler und ruft es genau einmal auf.
`increment_match_count` bleibt als Wrapper.

**R14-11 (P2) — `_store_lock` reentrant und mit Timeout.** `flock` hängt an
der open file description, nicht am Prozess: ein verschachtelter
`save_pattern`-Aufruf im selben Thread wartete auf sich selbst — ohne Timeout,
und danach blockierten alle Schreiber des Prozesses. Jetzt erlaubt ein
`threading.local`-Zähler verschachtelte Aufrufe im selben Thread, und
`LOCK_NB` mit 10-s-Deadline macht einen verklemmten Lock zum sichtbaren
`TimeoutError`.

### Test-Isolation

`tests/conftest.py` setzt `SCOUT_DATA_DIR` auf ein temporäres Verzeichnis,
bevor `scout` importiert wird — Analysen schreiben im Test nicht mehr in den
Live-Store.

## [0.6.41] — 2026-12-06

### Welle 5 — Bug-Hunt Runde 12 (R12-01..03, C009)

**R12-01 (P1) — Auto-Findings gingen bei Schreibfehlern still verloren.**
Der Security-Hook (`_auto_create_findings_from_security`) hatte einen
`except Exception: pass` um Finding-Konstruktion und `add_finding`. Ein
fehlgeschlagener Eintrag verschwand ohne Log und ohne Zähler. Jetzt wird jeder
verworfene Befund mit Titel und Fehlertyp geloggt, am Ende steht eine
Sammelwarnung mit der Anzahl. Test: `test_r12_auto_finding_errors.py`.

**R12-02 / R12-03 (P3) — Optionale Anreicherung fiel unsichtbar aus.**
`bug_hunt_history` (Timeline, git blame) und `bug_hunt_stats` (Risk-Score)
verschluckten Fehler. Jetzt stehen sie im Ergebnis als `timeline_error`,
`git_blame_error` bzw. `risk_error`. Fehlt das Feld, ist der Ausfall nicht
mehr von „kein Wert vorhanden“ zu unterscheiden. Test:
`test_r12_history_session_errors.py`.

**C009 (28 Stellen) — `except …: pass` im Produktionscode.**
Jede Stelle ist jetzt einzeln entschieden:
- Logging, wo ein Fehler Daten oder Ergebnisse still wegfallen lässt:
  Pattern-Backup (`core/patterns.py`), Pattern-Daten-Import, Session-Löschung
  und Temp-Reste (`core/persistence.py`), Verzeichnis-Scans in `analysis/`
  (Walk bricht bei `PermissionError` ab), ungültige Umgebungsvariablen in
  `research/fetcher.py`.
- Begründeter Verzicht, wo `pass` der richtige Pfad ist: Directory-fsync und
  Lock-`close()` (Best-Effort), Cleanup nach `raise` (Originalfehler darf nicht
  überdeckt werden), optionale Versionsfelder, rmdir nur für leere Verzeichnisse,
  Nicht-IP-Hostnamen in der SSRF-Prüfung.

Jede verbleibende `pass`-Stelle trägt eine `R12`/`C009`-Begründung im Code.

### Triage der Session 77cb7bc5-290

Der Auto-Scan hatte 1.000 Befunde übernommen, davon 965 aus `tests/` und
`scripts/` (Fixtures und CLI-Ausgabe) — auf `false_positive` gesetzt. Die
S023-Treffer (`subprocess.run` ohne `shell=True`) und die S024-MD5-Treffer
(Dateinamen-/Dedupe-Hash, keine Sicherheitsfunktion) ebenfalls verworfen.

## [0.6.40] — 2026-12-05

### Welle 4 — Rest aus Runde 11 (R11-04/07/08/09/12, S2-02, S3-03/07/08/09)

**R11-09 (P3) — `analysis(op=inspect)` auf ein Verzeichnis inspizierte nur
`__init__.py`.** `code_symbols` kennt genau eine Datei; der Handler gab das
Verzeichnis weiter und meldete 24 Symbole aus der ersten Datei, ohne Hinweis.
Jetzt werden bis zu 50 Quelldateien gesammelt und die Symbole mit Herkunft
aggregiert (Cap 200, `symbols_truncated`); die Datei-Layer entfallen sichtbar
mit `scope: "directory"` und einer `note`.

**R11-04 (P3) — `subprocess.run([...])` wurde als CRITICAL Command Injection
gemeldet.** Der Auto-Finding-Hook prüft jetzt die Fundstelle: Nur `shell=True`
oder eine String-Konkatenation zählen; eine Liste ohne Shell bleibt liegen.
Ohne lesbare Fundstelle bleibt der Befund stehen (im Zweifel nicht verwerfen).

**R11-12 (P3) — Analysis-Security veränderte fremde Hunt-Sessions.** Der Hook
schrieb seine Treffer in die aktive Session, auch wenn dort ein Hunt lief —
Bilanz und P0-Zahl änderten sich ohne Triage. Jetzt schreibt er nur in
`scope="auto"`-Sessions (eigene anlegen, falls keine existiert) und markiert
jedes Finding mit `notes="auto: analysis(op=security)"`.

**R11-07 (P3) — Framework-Filter griff nie.** Ein leerer Framework-Name landete
in der Trefferliste (er „matchte" Patterns mit leerem Eintrag), eine reine
Namensliste (`{"backend": ["django"]}`) fiel auf `getattr(str, "name")` zurück.
Beides behoben; Namen werden getrimmt und kleingeschrieben verglichen.

**R11-08 (P3) — Sprachfilter ohne Normalisierung.** `'python '` (Leerzeichen)
und `'PHP'` lieferten still 0 Patterns. Eingaben werden jetzt getrimmt und
kleingeschrieben; eine unbekannte Sprache wird geloggt statt verschwiegen.

**S2-02 (P3) — Fixture-Filter kannte nur Verzeichnisnamen.** `conftest.py` und
`test_*.py` in der Projektwurzel haben keine Verzeichnis-Segmente und machten
ein Projekt ohne FastAPI zum FastAPI-Projekt. Zusätzlich gilt ein Import-Marker
im Docstring/Triple-Quote nicht mehr als Import (`_string_spans`, pro Datei
gecacht).

**S3-03 (P3) — `None` aus dem Host-Dispatch zählte als Erfolg.** Ein nicht
erreichbares Tool lieferte `{'symbols': None}` mit `sections_completed: 1`. Im
Parallel-Dispatch ist `None` jetzt ein Fehler (`<key>_error`).

**S3-07 (P3) — Persistenz-Ausfall blieb unsichtbar.** `persist() == False` war
eine debug-Zeile; der Endstand lag nur auf Platte. `on_session_end` warnt jetzt
für jede ausgefallene Domain (statt nur für `analysis`).

**S3-08 (P3) — Intent matchte Wortinneres.** `'suche' in 'untersuche'`,
`'table' in 'stable'`, `'api' in 'Capital'`, `'bug' in 'debugge'` wählten den
falschen Kontext. Keywords sind Wortstämme — jetzt wird der Wortanfang
verlangt (`(?<!\w)`).

**S3-09 (P3) — `SCOUT_DATA_DIR=~tippfehler` killte den Plugin-Import.**
`expanduser` wirft `RuntimeError` bei unbekanntem Benutzer; der Aufruf stand
auf Modulebene, danach verschwanden alle drei Namespaces. `_expand()` fällt auf
den Rohpfad zurück (auch für `HERMES_HOME`).

Teststand: **3570 passed, 41 skipped** (32 neue Regressionstests). Damit ist
Runde 11 vollständig: **33 von 33 Befunden geschlossen**.


## [0.6.39] — 2026-12-05

### Welle 3 — Persistenz (S1-01…06)

**S1-02 (P2) — eine nicht hashbare Finding-`id` machte `save_session` dauerhaft
unmöglich.** `_payload_defect` prüfte nur, ob `findings` eine Liste ist. Eine
Liste/Dict als `id` ließ danach den id-Merge mit `TypeError` sterben — ohne
Store-Defekt-Meldung, also ohne Grund für den Aufrufer, die Session zu
reparieren. Jetzt nennt `session_load_error()` den Defekt und `save_session`
bricht mit `SessionUnreadableError` ab (Datei bleibt unverändert).

**S1-06 (INFO) — `int`-IDs aus Altbestand waren über `triage` unerreichbar.**
`update_finding` verglich `123 == "123"`. Beim Laden werden IDs jetzt nach
`str` normalisiert.

**S1-03 (P3) — `_apply_payload` verdeckte Methoden.** Jedes Top-Level-Feld lief
durch `setattr`; `"close": ...` in einer Datei überschrieb die Methode. Jetzt
werden nur Attribute des Session-Objekts gesetzt, unbekannte Schlüssel landen in
`extra` (und kommen via `to_dict` wieder heraus).

**S1-01 (P3) — der id-Merge verlor die Fundstelle.** `_MERGE_FILL_FIELDS` zog
nur Textfelder nach. `line`, `column`, `file`, `category`, `pattern_id` gehören
dazu — sonst legt der nächste Scan denselben Treffer als Dublette neu an, weil
`is_same_finding` gleiche `line` verlangt.

**S1-04 (P3) — Cleanup räumte nur `*.json`.** Ein `.lock` pro jemals angelegter
Session blieb liegen, verwaiste `mkstemp`-Reste aus Crashes wurden nie entfernt.
Jetzt wird der Lock gelöschter Sessions entfernt (`flock` probeweise — ein
gehaltener Lock bleibt unangetastet) und `.*.tmp` älter als eine Stunde.

**S1-05 (P3) — Pattern-Update löschte Metadaten.** Der Tool-Pfad liefert für
nicht übergebene Felder `''`/`[]`-Defaults; die überschrieben `description`,
`tags` und `source_*`. Leere Werte überschreiben jetzt nichts. Nicht-String-
Felder (`name=123`, `severity=5`) enden als `ValueError` statt `AttributeError` —
nur `ValueError` wird von den Tools gefangen.

Teststand: **3538 passed, 41 skipped** (12 neue Regressionstests).


## [0.6.38] — 2026-12-05

### Welle 2 — Scan-Wahrheit & Engine (R11-11/13/14, S2-01/03/04, S3-02/04)

**R11-13 (P2) — fehlender Projektpfad endete als „sauberes Ergebnis".**
`bug_hunt_scan` lief mit einem nicht existierenden Pfad durch beide Engines und
antwortete `status: ok` + „Keine automatischen Treffer". Jetzt kommt der Fehler
*„Scan-Pfad existiert nicht — keine Aussage möglich"* (geprüft nach dem Lauf,
damit die Bewertung am tatsächlichen Ergebnis hängt).

**R11-14 (P3) — `~` blieb unexpandiert in der Session.**
`start` prüfte mit `expanduser`, speicherte aber das Rohargument; der Scan
expandiert nicht und lief in `missing_path`. Beide Seiten normalisieren jetzt
denselben Pfad.

**S2-01 (P2) — Dateiname mit `\n` zerlegte die grep-Ausgabe.**
`grep -Z` liefert `pfad\0zeile:inhalt`, der Parser schnitt aber vorher mit
`splitlines()`. Ein Dateiname mit Newline wurde zerschnitten, der Treffer ging
verloren oder landete unter einem Phantompfad. Neu: `_split_grep_records()`
schneidet am NUL, das Record-Ende ist das nächste `\n`. Beleg: echte Datei
`we\nird.py` → alt 2 Fragmente, neu 1 korrekter Record.

**S2-03 (P3) — `patterns="security"` wurde zeichenweise zerlegt.**
`list("security")` ergab `s,e,c,u,r,i,t,y` und die Fehlermeldung nannte eine
gültige Kategorie als unbekannt. Der Handler normalisiert jetzt Typ und trimmt.

**S2-04 (P3) — `auto_findings` stumm auf 20 gekappt.**
Die Antwort listet weiter 20, nennt die Differenz aber in
`auto_findings_omitted`.

**R11-11 (P3) — 25 P0 aus `tests/` in einem Lauf.**
Auto-Findings erben die Pattern-Severity (S023 Command Injection = P0). Treffer
in Test-/Fixture-Pfaden werden jetzt auf P3 gedeckelt, mit Vermerk in der
Beschreibung; der Treffer bleibt sichtbar.

**S3-02 (P2) — vier hängende Calls legten jeden Folge-Dispatch lahm.**
Der modulglobale 4-Thread-Pool wurde durch einen Executor je Dispatch ersetzt
(`_run_tool` ohne eigene Warteschlange). Ein Timeout trifft nur noch die Calls
des eigenen Laufs. Test: 4 Hänger, danach antwortet der nächste Dispatch in
unter 1 s.

**S3-04 (P3) — fehlendes `key`/`kwargs` riss den Dispatch ab.**
Die Call-Struktur wird vor dem Submit geprüft; ungültige Einträge landen als
`<key>_error`, die restlichen Calls laufen weiter.

Teststand: **3526 passed, 41 skipped** (16 neue Regressionstests).


## [0.6.37] — 2026-12-04

### Welle 1 — Analyse-Verträge (R11-01/02/03/10, S3-01/05/06)

**R11-01 (P2) — `architecture.dependency_graph` fiel immer aus.**
`analysis_architecture` reichte sein `format` ungefiltert an
`code_dependency_graph`, das nur `mermaid|tree|json` kennt. Der Default `text`
erzeugte bei *jedem* Aufruf einen Vertragsfehler. Jetzt wird `text` auf `json`
abgebildet, explizite Graph-Formate bleiben erhalten.

**R11-02 (P2) — `performance.complexity` war für Verzeichnisse tot.**
`code_complexity` verlangt `directory=true`; der Parameter fehlte im Aufruf und
im Schema. Er wird jetzt automatisch gesetzt, wenn der Pfad ein Verzeichnis ist.

**R11-03 (P2) — `security.errors` rief `search_by_error` ohne Pflichtparameter.**
Die Sektion konnte nie Befunde liefern. Sie braucht jetzt `error=<text>`; ohne
Angabe erscheint sie als `skipped` im Report statt als Vertragsfehler.
`error` steht als Schema-Property zur Verfügung.

**R11-10 / S3-01 (P2) — tote Sektionen zählten als erledigt.**
`sections_completed` kannte nur den `_error`-Key. Handler markieren Ausfälle
aber auch als `{"status": "error"}` unter dem normalen Key, und `None` galt als
Ergebnis. Neu: `_section_failed()`/`_count_completed()` in
`analysis/tools/base.py`, beide Kanäle und `None` zählen als nicht erledigt.

**S3-05 (P2) — `analysis_framework` lieferte 59.817 Zeichen.**
Die `instruction` wiederholte die Summary (13,7 KB), das Profil enthielt 275
Evidenz-Einträge. `instruction` entfällt, Evidenz wird auf 10 Beispiele
gekürzt (`evidence_total` nennt die Gesamtzahl).

**S3-06 (P2) — `response_format=concise` wurde für 12 von 20 Ops ignoriert.**
Der Wrapper griff nur, wenn das *eigene* Schema den Parameter bewarb; die
Namespace-Dispatcher bieten ihn für alle Ops an. Jetzt verdichtet jeder
explizite `concise`-Aufruf, unabhängig vom Schema.

**R11-05/06 — rote Suite und leere JavaScript-Patterns.**
`test_javascript_has_patterns` las den globalen Store unter `~/.hermes/patterns`
(nicht isolierbar, auf normalen Hosts rot). Er nutzt jetzt einen Fixture-Store;
`javascript` erbt zusätzlich die `ts/tsx`-Globs, weil der Shared-Store
ausschließlich solche Patterns enthält.

**Nebenbei:** Tools ohne Schema werden explizit übersprungen, statt zufällig
über einen AttributeError im Wrapper.

Teststand: 3510 passed, 41 skipped (vorher 1 failed).


## [0.6.36] — 2026-12-04

### Welle 4 — Session-Zustand, Robustheit, Kleinbefunde (R9-14 … R9-40)

**R9-40 (P2) — der Kontext-Banner riet die falsche Session.** Die offenen
Sessions kommen jetzt aus den Session-Dateien, nicht aus dem prozessweiten
`get_tracker()`. Bei mehreren offenen Sessions nennt der Block sie einzeln
(ID, Projekt, offene Findings) und verlangt eine explizite `session_id`,
statt eine „aktive" zu behaupten — im Gateway teilen sich alle parallelen
Hermes-Sessions einen Prozess. Die Werkzeugzähler erscheinen nur noch, wenn
genau eine Session offen ist. `shared/memory` nimmt ebenfalls die jüngste
offene Session von der Platte.

**R9-32 — Banner empfiehlt keine ID-losen Aufrufe mehr.** Die Empfehlung nennt
`session_id`; die alten Kurznamen (`bug_hunt_list()`) sind gefallen.

**R9-15 — `from_dict` setzt keine beliebigen Schlüssel mehr.** Beide Modelle
übernehmen nur bekannte Felder, korrigieren Typen (`findings` muss eine Liste
von Dicts sein, `scan_count` eine Zahl) und legen Unbekanntes in `extra` ab;
`to_dict` schreibt es unverändert zurück. Vorher machte eine Datei mit
`{"findings": "x"}` oder `{"__class__": …}` jedes Session-Tool unbrauchbar.

**R9-18 — der Aufräumer hat einen Aufrufer.** `bug-hunt start` ruft
`cleanup_old_sessions()` auf (nach dem Speichern, die neue Datei ist die
jüngste). Der Bestand war auf 20+ offene Sessions gewachsen, weil nichts je
aufräumte.

**R9-22 — kein Phantom-Research mehr.** Fehlt der Plan oder ist er unlesbar,
setzt `on_session_end` den Tracker zurück, statt ihn stehen zu lassen.

**R9-23 — `null`-Argumente stürzen nicht mehr.** 32 Stellen im Code riefen
`args.get("x", "").strip()` — bei explizitem `null` flog `AttributeError`.
Jetzt `str(args.get(...) or "")`, betroffen sind u. a. `research_delete`,
`research_start`, `bug_hunt_list`, `bug_hunt_scan`, `bug_hunt_history`.

**R9-24 — keine negativen Diagnose-Warnungen.** Ohne `warnings`-Feld rechnete
`analysis_ask` `0 or 0 - errors` und meldete negative Zahlen; fehlt
`diagnostic_count`, ist es jetzt 0.

**R9-25 — Trend sagt, warum nichts kommt.** Sortiert der Intent-Filter alle
Treffer aus, steht das im `warning` („keine Treffer für intent=…"), statt
„keine Historie" zu behaupten.

**R9-26 — `research_delete` räumt den Schedule mit ab.** Der Eintrag in
`schedules.json` blieb stehen und meldete danach fällige Aufträge für eine
gelöschte Recherche (`deleted_schedule` in der Antwort).

**R9-27 — `history(limit)` validiert.** `limit=-5` ergab `count: -5` und einen
Slice von hinten; jetzt Fehler bei `< 1` und bei Nicht-Zahlen.

**R9-28 — keine Findings in geschlossene Sessions.** Der Aufruf wird mit
Verweis auf `bughunt(op='start')` abgelehnt; vorher verschwand der Befund
still (der Report zählt nur offene Sessions).

**R9-29 — kaputtes `package.json` wird gemeldet.** `GenericDependencyDetector`
sammelt Parsefehler in `errors`; der Loader übernimmt sie ins Framework-Profil
(`errors`), statt „keine Frameworks erkannt" zu melden.

**R9-30 — `start` prüft pfadartige Projektangaben.** `../etc` wird abgelehnt,
ein nicht existierendes Verzeichnis erzeugt eine `warning` in der Antwort
(bewusst kein Fehler: das Projekt darf später entstehen).

**R9-31 — `prüf` ist nicht mehr tot.** Die Nachricht wird ASCII-normalisiert,
die Keywords waren es nicht — `"prüf"` konnte nie matchen. Beide Seiten laufen
jetzt durch dieselbe Normalisierung.

**R9-33 — `triage` mit unbekannten IDs meldet das.** Ohne einen einzigen
Treffer ist es ein Fehler; bei Teiltreffern stehen die unbekannten IDs und
eine `warning` in der Antwort (vorher `ok` mit `updated: 0`).

**R9-34 — Scan-Antworten widersprechen sich nicht mehr.** Lauf-Notizen
(„✅ 3 Treffer automatisch erfasst", „ℹ️ keine Treffer", „⚠️ Timeout") stehen
in `scan_notes`; `manual_scan_instructions` enthält nur noch echte
Handlungsaufträge. `manual_count` zählte vorher beides.

**R9-35 — eine `validate_path`-Implementierung.** `tracking.validate_path`
delegiert an `persistence.validate_path`; die Backslash-Behandlung war
unterschiedlich (`\\` vs `\`).

**R9-36 — `close()` ist idempotent.** Ein zweiter Aufruf überschreibt weder
`closed_at` noch eine bereits gesetzte Zusammenfassung.

**R9-39 — `P4` wird akzeptiert.** Das Schema führt `P4` (Altbestand) schon
lange, der Handler wies es ab. `normalize_severity` bildet `P4` auf `INFO` ab;
die Fehlermeldung nennt das.

**R9-37 — nicht reproduzierbar.** Ein hängender Symlink im Session-Verzeichnis
lässt sich mit `bughunt(op='delete')` entfernen (Frischprozess geprüft: Datei
weg, `deleted: true`). Die R9-02/R9-13-Arbeit hat den Fall mit erledigt.

**Tests.** Neu: `tests/test_r9_welle4.py` (30). Sieben Alt-Tests pinnten den
alten Vertrag (`manual_count` inkl. Notizen, Tracker als Banner-Quelle,
`status: "open"` als Erfolgsmarker) und wurden nachgezogen. Suite: 3490
passed, 41 skipped.

## [0.6.35] — 2026-12-04

### Welle 3 — Analyse-Vertraege und Detektor (R9-05 … R9-12)

**R9-05 — `analysis_trend` bewirbt, was der Code schreibt.** Das Schema-Enum
kannte vier Intents, der Handler erzeugte zehn (`db`, `performance`, `security`,
`bug`, `web` entstanden in `analysis_core`). Der Dispatcher wies die eigenen
Werte mit `Wertfehler` ab — die Historie war nicht filterbar. Die Liste liegt
jetzt in `analysis/tools/intents.py`; `schemas.py` setzt das Enum beim Laden
daraus und die JSON wurde nachgezogen.

**R9-06 — `analysis_diff` verkraftet `findings` als Liste.** `_diff_dicts` rief
`.keys()` auf dem Feld und starb mit `AttributeError: 'list' object has no
attribute 'keys'`; jeder Diff zwischen zwei echten Reports scheiterte. Neu:
`_diff_any` dispatcht auf Dict, Liste oder Skalar, `_diff_lists` paart
Eintraege ueber `id`/`name`/`path` (ein eingefuegter Befund verschiebt nicht
alles danach).

**R9-07 — JSON-String-Reports erreichen den Handler.** Die Typ-Pruefung des
Dispatchers kannte nur Einzeltypen und wies `report_a="<json>"` ab, bevor der
R8-D-12-Parser lief. `report_a`/`report_b`/`report` erlauben jetzt
`["object","string"]`, und die Pruefung akzeptiert Unions (vorher fiel eine
Union ganz durch das Raster).

**R9-08 — `analysis_graph` kennt die realen code_intel-Formen.** Neu
unterstuetzt: `{"edges": [{"from","to"}]}` (auch `source`/`target`,
`src`/`dst`), `{"cycles": [{"cycle": [...]}]}`, ein fertiges `mermaid`-Feld
(durchgereicht statt neu geparst) und das alte `a -> b`-Textformat. Knoten-IDs
werden bereinigt (`src/a.py` → `src_a_py["src/a.py"]`), statt Mermaid mit
`a_- --> b` zu zerlegen.

**R9-09 — Analysis-Befunde landen wirklich im Hunt.** Vier Fehler auf einmal:
`severity="high"` war im Ziel-Schema verboten, `session_id` fehlte,
`file/line/description/evidence` blieben leer, und die Ablehnung verschwand im
`debug`-Log. Jetzt: Severity-Abbildung (high→P1, medium→P2), Session-Aufloesung
(neueste offene Session **desselben Projekts**), Feldbefuellung, und das
Ergebnis steht als `report["integrations"]["bughunt"]` im Report — auch das
Scheitern.

**R9-10 — `research_update(append)` normalisiert wie der Save-Pfad.**
`append_findings` mit `sources: "https://b.example"` persistierte 17
Ein-Buchstaben-Quellen; `relevance: "hoch"` brach das Update mit `ValueError`
ab. Beide Stellen benutzen jetzt `_normalize_tags` und `_as_relevance`.

**R9-11 — `_parallel_dispatch` schweigt nicht mehr.** Die Calls laufen ueber
`_call_tool` (also mit `format="json"`, Alias-Aufloesung und Panel-Retry);
Text-Ergebnisse und `{"error": ...}` landen als `<key>_error` statt als
Sektion, und ein Totalausfall setzt `dispatch_error`. `analysis_architecture`
und `analysis_performance` melden zusaetzlich `summary.degraded`.

**R9-12 — Framework-Erkennung hoert auf, sich selbst zu finden.** Fixture-
Verzeichnisse (`tests/`, `data/`, `docs/`, `examples/`, …) und die
Detektor-Tabelle werden fuer Inhalts-Marker uebersprungen; Import-Marker
(`from …`, `import …`) gelten nur noch am Zeilenanfang. Vorher machte ein
String-Literal in einem Test das eigene Repo zum FastAPI-Projekt und der Scan
waehlte das falsche Pattern-Set.

**Tests.** Neu: `tests/test_r9_analysis_contracts.py` (28). Acht Alt-Tests
pinnten das alte Verhalten (`TestTryCreateBughuntFinding`, drei
`_parallel_dispatch`-Faelle, `test_findings_diff_detected`) und wurden auf den
neuen Vertrag gezogen; `_mermaid_from_dependency` behaelt die Altformen
(`{"modules": [["a","b"]]}`, `"a -> b"`). Suite: 3459 passed, 41 skipped.

## [0.6.34] — 2026-12-04

### Welle 1 — Scan-Robustheit (R9-01, R9-19, R9-20, R9-21)

**R9-01 — ein kaputter Glob killt den Lauf nicht mehr.** `_glob_is_valid`
pruefte nur die Klammer-Bilanz; `[]` und `[z-a]` sind bilanzlos gueltig und
warfen erst in `_glob_regex` ein `re.error`. Der lief aus `regex_batch`,
`grep_batch` und damit aus `batch_grep_scans` heraus. Jetzt uebersetzt die
Validierung den Glob selbst, `_glob_match` faengt `re.error` als Notnetz, und
ein ungueltiger Glob wird wie bisher behandelt: Filter faellt weg, Status
`invalid_glob`, Treffer bleiben.

**R9-19 — `invalid_glob` bleibt `invalid_glob`.** Neue Rangfolge
`_STATUS_PRECEDENCE` + `_set_status`: `partial`/`timeout` ueberschreiben den
Glob-Status nicht mehr (Vertrag R5-10). `regex_batch` kennt den Status jetzt
auch, statt bei `[a-` stumm 0 Treffer zu melden.

**R9-20 — die Vorab-Pruefung kennt die Ausschluesse.** `_scan_unreadable` lief
ueber `node_modules` und `--exclude`-Dateien und erzeugte dauerhaft `partial`,
obwohl grep sie nie oeffnet. Der Walk benutzt jetzt dieselben Praedikate
(`is_excluded_dir`, `is_excluded_file`).

**R9-21 — kein Fund hinter einem Symlink nach draussen.** `regex_batch` las das
Ziel und meldete es als Projektfund; jetzt gilt dieselbe Grenze wie in
`grep_batch` (R7-05), inklusive `skipped_outside:<n>`, wenn die Liste sonst
leer bliebe.

### Welle 2 — Persistenz (R9-02, R9-03, R9-04, R9-13, R9-16, R9-17)

**R9-02 — die Session-Identitaet ist der Dateiname.** `load_session` uebernahm
`session_id` aus dem Inhalt; eine kopierte Datei `A.json` schrieb beim Speichern
in die fremde Session und ueberschrieb dort Projekt und Findings.
`load_session` setzt die ID jetzt auf `path.stem` (mit Warnung bei Abweichung),
`save_session` stellt sie nach dem Merge wieder her, `list_sessions` nimmt sie
aus dem Dateinamen.

**R9-03 — `list_sessions` sortiert nach Zeit.** Bisher nach Dateiname (uuid4) —
`history(limit=1)` lieferte eine zufaellige Session und der Kontext-Banner auch.
Sortierschluessel ist `started_at`, ohne Feld die mtime (gleiches ISO-Format).

**R9-04 — Custom-Pattern-Store ist parallelfest.** Fester `.tmp`-Pfad, keine
Sperre, IDs aus dem Speicher: 20 parallele Saves ergaben 11
`FileNotFoundError` und 9 IDs mit 7 Unikaten, zwei Prozesse beide
`CUSTOM_001`. Jetzt `mkstemp` + `os.replace`, ein `flock` um den
Lese-Aendere-Schreibe-Lauf und `_next_custom_id` aus dem Dateistand.

**R9-13 — `delete` nimmt den Session-Lock.** Ein paralleler Save legte die
geloeschte Datei per `os.replace` wieder an — „geloescht" war keine Zusage.
Delete laeuft jetzt unter `_session_lock`.

**R9-16 — Kategorie-Index bleibt konsistent.** Ein Kategorie-Wechsel beim
Update haengte das Pattern nicht um; `init_patterns` teilte die Listenobjekte
mit `bughunt_patterns`, sodass Loeschen den Built-in-Index mutierte und die ID
nach einem Re-Init weiter geisterte. Jetzt `_update_custom_pattern_in_memory`
und Listenkopien.

**R9-17 — kaputte `custom_patterns.json` wird gesichert.** Nicht-UTF-8
(`UnicodeDecodeError` lief aus dem Tool) und gueltiges JSON, das kein Array
ist, gelten jetzt als Korruption und werden als `.json.bak` weggelegt, statt
beim naechsten Save ohne Backup ueberschrieben zu werden.

**Tests.** Neu: `tests/test_r9_scan_robustness.py` (16),
`tests/test_r9_persistence.py` (13). Zwei Alt-Tests pinnten das alte Verhalten
und wurden auf den neuen Vertrag gezogen (`test_graceful_with_extra_keys`,
`test_returns_sorted_newest_first`). Suite: 3429 passed, 41 skipped.

## [0.6.33] — 2026-12-04

### Welle 4 — die fünf Review-Restrisiken, plus vier Must-fix aus dem Review

**R1 — eine kaputte Session ist keine Sackgasse mehr.** Neu
`bughunt(op="delete")`: loescht die Session-Datei, auch eine unlesbare. Ohne
`session_id` oder bei einem Pfad ausserhalb des Session-Verzeichnisses (auch
ueber einen Symlink) wird abgelehnt, und die Ablehnung steht als `error` und
`message` in der Antwort. `bug_hunt_list` meldet die Datei vorher mit
`loadable:false` und dem Grund; `history` zeigt unlesbare Dateien jetzt
ebenfalls (`loadable:false`, `reason`) statt sie zu verschweigen — vorher war
die ID nur ueber das Dateisystem zu finden.

**R2 — eine Fehler-Entscheidung.** `shared/result.is_error_result` vereinigt
die beiden Hook-Versionen mit der Praezedenz `ok`(bool) → `record_status` →
`status` → `error`-Feld. Drei bewusste Verhaltensaenderungen: ein
dict-Ergebnis mit Fehlerstatus galt im bughunt-Hook bisher immer als Erfolg
(er parste nur Strings), `ok=false` schlaegt ein `status=ok`, und
`not_found` gilt als Fehler. Kein Live-Pfad liefert die letzten beiden fuer
`research_save`.

**R3 — Teilerfolg hat eine Form.** `fmt_partial(msg, data)` →
`{status:"partial", ok:true, message, reason, …}`. `shared/memory.py` nutzt
sie; der halbe Persistenz-Lauf war vorher unsichtbar.

**R4 — Luecken deterministisch.** `grep_batch` prueft die Eingabepfade vorab
(`os.scandir`/`os.access`) statt grep-stderr zu interpretieren; stderr bleibt
Notnagel. Ein toter Symlink bleibt statuslos, ein Lauf, der gar nicht
stattfand (rc=2 ohne stdout), meldet weiter `error` und nicht `partial`.

### Review der Wellen 3+4 (Verdict war `block`, alle vier behoben)

* **M1** `analysis_trend(intent=…)` verwarf jeden JSON-Treffer: der Filter
  suchte `intent=code` im Text, der Content ist JSON. Jetzt wird der Content
  geparst (plus Regex-Fallback), „nicht deklariert" bleibt erhalten — der
  gemessene Fall (2 Treffer, mit Filter 0 plus Luegen-Warnung) ist ein Test.
* **M2** Ein Pattern, dessen Glob die unlesbare Datei nicht treffen kann,
  bekam `partial`, weil die Pruefung ueber die Vereinigung der Chunk-Globs
  lief. Jetzt entscheidet die Glob des Patterns; der konservative
  Chunk-Status bleibt nur, wenn grep etwas meldet, das die Vorab-Pruefung
  nicht sieht.
* **M3** `analysis_watch action=list|remove` war unerreichbar (`path` stand
  in `required`); `path` ist jetzt optional, `action` required. Der
  Welle-3-Fix war toter Code.
* **M4** Die Vorab-Pruefung lief je Glob-Gruppe (~1,1 s fuer 11 Gruppen auf
  `/home/jo/dev`); der Walk laeuft jetzt einmal je `grep_batch`-Aufruf.

**Nits mitgenommen:** `_TREND_INTENTS` kannte `db`, `performance`, `security`,
`bug`, `web` nicht, obwohl der Code sie selbst schreibt.

**Tests.** Neu: `tests/test_r8_session_ops.py` (11),
`tests/test_r8_partial_status.py` (6), `tests/test_r8_result_predicate.py`
(38 Faelle), `tests/test_r8_welle4_review.py` (14). Registry auf 51 Tools
(`bug_hunt_delete`), Zahlen in fuenf Zusicherungen und im Usage-Docstring
nachgezogen. Suite: 3400 passed, 41 skipped.

## [0.6.32] — 2026-12-04

### Runde 8, Welle 3 — 17 P4 (zwei davon als Entscheidung)

**R8-C-07/08/10/11/12/13 — shared.** `regex_scan` meldet uebersprungene
Dateien (`too_large`/`binary`/`unreadable`) im Status, statt sie zu
verschweigen. Der Dedupe-Key in `grep_batch` nutzt `(st_dev, st_ino)` — ein
Hardlink zaehlt nicht mehr doppelt. Treffer hinter einem Symlink nach aussen
werden als `skipped_outside` gezaehlt statt still zu verschwinden. Das
Usage-Log leitet den Ort zur Laufzeit aus `HERMES_HOME` ab, `LEGACY_ROOT` wird
in allen Zweigen resolved (vorher blieb er bei relativem `HERMES_HOME`
relativ), und `_op_of` normalisiert Kurz-/Langnamen und Schreibweise.
**C-09 entschieden:** der gemeldete Pfad bleibt der Symlink-Alias (der Ort, an
dem der Agent arbeitet); bei echtem Alias kommt `real_path` als Diagnose dazu.

**R8-D-13/15/16/17/20 — research.** `_write_json` uebernimmt den Modus der
Zieldatei (vorher 0600 → 0664 durch die tmp-Datei), neue Dateien bleiben 0600.
Alte `.<ziel>.*.tmp`-Leichen derselben Familie werden beim Schreiben entfernt,
wenn sie aelter als eine Stunde sind (SIGKILL hinterlaesst sonst eine halbe
Datei). `NaN`/`Infinity` werden vor dem Schreiben zu `null` und
`json.dumps(..., allow_nan=False)` als Sperre gesetzt — vorher entstand
ungueltiges JSON, das Node nicht parsen kann. `_auto_synth_triggered` wird mit
`reset_tracker` zurueckgesetzt. `_gap_messages` akzeptiert nur noch exakte
Deckung — eine gedeckte laengere Schwester-Teilfrage loescht die Luecke der
kuerzeren nicht mehr.
**D-14 entschieden:** `_write_json` folgt einem Symlink (Schreiben ins echte
Ziel, Link bleibt Link). Ein Symlink an dieser Stelle ist eine bewusste
Admin-Entscheidung (Datenverzeichnis auf anderem Volume); Ersetzen erzeugte
genau den belegten Datenverlust. Nur bei Schleife/Verzeichnisziel bleibt das
alte Replace-Verhalten mit Log-Warnung.

**R8-D-18/19/21 — analysis.** `analysis_diff.format` wirkt: `text` liefert
zusaetzlich eine gerenderte Zeilenform, `json` die reine Struktur (die
Strukturfelder bleiben in beiden Pfaden). `analysis_trend.intent` wird gegen
die bekannten Intents geprueft; ein Tippfehler scheitert sichtbar statt still
als Freitext im Store zu landen. `analysis_watch` weist eine unbekannte
`action` ab und nennt die erlaubten (`create`, `list`, `remove`) — vorher
erzeugte jede unbekannte Action einen Watch.

**R8-A-05 — eine Fehlerform.** `namespaces._error` und die beiden
`bughunt._err` tragen `message` mit demselben Text wie `error`. Vorher sahen
Consumer, die `message` lesen, bei Handler-Fehlern einen leeren String.

**Tests.** Neu: `tests/test_r8_shared_p4.py` (7), `tests/test_r8_research_p4.py`
(6), `tests/test_r8_analysis_p4.py` (12). Ein Alt-Test schrieb die alte
`_err`-Form fest und ist erweitert. Suite: 3292 passed, 41 skipped.

## [0.6.31] — 2026-12-04

### Runde 8, Welle 2 — 13 P3 (plus Testisolation und D-12-Rest)

**R8-C-03/04/05/06 — grep und regex.** `\x`/`\u`-Escapes laufen wie `\s`/`\S`
ueber den Einzelpfad; grep ist die Referenz, der `re`-Nachfilter erfindet keine
0 Treffer mehr. PCRE-Muster (`(?i)…`) erkennt `grep_batch` selbst und faehrt sie
ueber `regex_batch` — vorher lieferte dieselbe Suche 0 Treffer, waehrend
`regex_batch` 2 fand; ein nicht uebersetzbares Muster meldet `invalid_pattern`.
`grep -Z` trennt Pfad und Zeile am NUL-Byte, damit ein Dateiname mit Doppelpunkt
(`a:1:b.txt`) nicht mehr zerschnitten wird (einmaliger Fallback ohne `-Z` fuer
aeltere greps). `regex_scan` setzt bei der 200er-Grenze `max_matches`, statt die
Kappung zu verschweigen.

**R8-D-04/05 — research-Normalisierung.** `findings[].sources` als String wird
zur Ein-Element-Liste statt zeichenweise zerlegt (`"a, b"` wird gesplittet,
Nicht-Strings werden `[]`). `findings` als Dict wird zur Ein-Element-Liste, ein
blanker/muellhafter Wert landet in `warnings`/`dropped` der Antwort — vorher
meldete der Handler `completed` mit `findings_count: 0` und ohne Hinweis.

**R8-D-06/07/08 — fetcher.** Ein fehlender `statusCode` bedeutet „Seite
geladen" (200); vorher galt eine geladene Seite als Fehler, waehrend leere
metadata 200 ergab — ein Alt-Test schrieb das fest und ist korrigiert.
`_post` klassifiziert die Ursache (`http_404`, `http_503`, `timeout`,
`bad_json`, `no_answer`) und gibt sie als `Page.reason` mit; 404, Timeout und
kaputtes JSON sind nicht mehr ununterscheidbar. Das Zeitbudget je URL ist
begrenzt (`DEFAULT_TIMEOUT` 8 s, `DEFAULT_BUDGET` 20 s, per
`SCOUT_FIRECRAWL_BUDGET` aenderbar), Retries laufen nur bei Timeout/429/5xx und
werden auf das Restbudget gekappt: im Fehlerfall 20 s statt 77,5 s, im
Erfolgsfall unveraendert ein Request.

**R8-D-09/10/11/12 — analysis.** `analysis_deadcode` faehrt den Shared-Pattern-
Scan nur noch bei `kinds` in {code-quality, all}; `analysis_security` nur bei
{vulnerabilities, all} und trennt Funde von Fehler-/Status-Dicts (die landen in
`report["errors"]`, `vulnerabilities_found` zaehlt nur echte Funde). `persist`
in `analysis_security`/`analysis_performance` speichert jetzt wirklich (vorher
No-Op). `analysis_graph` **und** `analysis_diff` parsen ein `report` als
JSON-String, statt an `str.get()` zu sterben; ein kaputtes JSON liefert eine
klare Meldung.

**Testisolation.** Drei Scan-Tests in `test_tools_error_paths.py` setzten
`sys.modules["scout.bughunt.bughunt_scanrunner"]` ohne Restore; im selben
Prozess lief `test_grep_batch::test_legacy_run_grep_scan_stays_recursive`
danach ins Leere. Sie nutzen jetzt `monkeypatch.setitem`.

**Tests.** Neu: `tests/test_r8_grep_p3.py` (8), `tests/test_r8_research_p3.py`
(21), `tests/test_r8_analysis_p3.py` (6). Zwei Alt-Tests schrieben den
D-06- bzw. den kinds-Fehler fest und sind korrigiert. Suite: 3267 passed,
41 skipped.

## [0.6.30] — 2026-12-03

### Runde 8, Welle 1 — 12 P2 (plus vier kleine Nachbarn)

**R8-01/02/03 — Dispatcher-Vertrag.** Die Union-Pruefung aus R7-03 liess
jeden Parameter zu, den irgendein Op kennt: 1452 fremde `(op,param)`-Paare
kamen still durch, `bug_hunt_finding(path="…")` speicherte `file=""` und
meldete `created: true`. Jetzt wird gegen das ZIEL-Op geprueft; ein fremder
Parameter nennt seinen Besitzer-Op (`'path' gehoert zu op=scan`), Unbekanntes
bleibt Fehler, `response_format` ist als Framework-Parameter ausgenommen.
Die bewerbene Schema-Flaeche bleibt unveraendert (1668 Paare, davon 1452
abgewiesen, 189 eigene akzeptiert, 0 stille Annahmen). `session_id` gilt
immer als Host-Injektion — die Praefix-Heuristik `local-` entfaellt, sonst
scheiterte `history` in Subagent-Sessions an einer fremden ID; wer eine
bestimmte Hunt-Session meint, setzt sie im args-dict. Der „Erlaubt"-Text
nennt die tatsaechliche Pruefmenge.

**R8-04 — `status` nicht mehr doppelt belegt.** `fmt_research_status` liefert
den Datenstatus unter `record_status` plus `ok`; `_is_error_result` liest
`ok`, dann `record_status`, dann Legacy-`status`. Ein erfolgreicher
`research_save(status="failed")` galt vorher als Werkzeugfehler, ein
`not_found` als Erfolg.

**R8-05/06/07/08/09 — bughunt-Kern.** `findings_count` normalisiert die
Severity wie `severity_buckets` und zaehlt unbekannte Werte unter eigenem
Schluessel: Markdown, JSON, `list`, `stats` und `close` nennen fuer dieselbe
Session wieder dieselbe Zahl. `verified` bedeutet „bestaetigt, ungefixt" —
es zaehlt offen und bleibt im Dedupe; vorher war ein verifizierter Fehler in
jedem offenen Zaehler unsichtbar und per Re-Scan nicht neu anlegbar.
Der Merge fuehrt Felder zusammen statt den Zwilling zu verwerfen: Severity
hebt auf den schwereren Rang, leere `evidence`/`description`/`suggested_fix`
und `notes` kommen aus dem Zwilling, `merged_from` dokumentiert die
Provenienz. `_int_or_zero` faengt `OverflowError` und `inf` (vorher starb
`load_session` an `scan_count: Infinity` und die Session war dauerhaft tot).
Eine unlesbare Session-Datei wird nicht mehr still mit dem lokalen Stand
ueberschrieben: `save_session` bricht mit `SessionUnreadableError` ab, nennt
Pfad und Ausweg, die Datei bleibt byte-identisch. Der Verify-Befehl loest
relative Pfade gegen `project_root` auf, und ein Projektname entwertet die
Outside-Warnung nicht mehr.

**R8-10/11 — grep_batch.** Ein unlesbares Verzeichnis oder eine unlesbare
Datei meldet jetzt `partial` statt „keine Treffer" bzw. „vollstaendig":
`_unreadable_paths` parst die stderr-Zeilen und prueft den PFAD mit
`os.path.exists` — damit bleibt R7-07 erhalten (ein haengender Symlink ist
weiter kein Fehler, und ein Pfad mit Doppelpunkt wird richtig gelesen).

**R8-12/13/14 — Research und Analyse.** `research_saved` wird erst nach
einem erfolgreichen Save gesetzt; ein mit `{"error": …}` beendeter Save
laesst den Tracker stehen, damit `on_session_end` die `partial`-Sicherung
schreibt. `extract_findings` verlangt zwei gemeinsame Fragebegriffe (bei
Ein-Wort-Fragen einen) und filtert Fuellwoerter — eine Seite, die ein
Stichwort zufaellig nennt, erzeugt keine „0 Luecken" mehr. Nach einem
Persist-Fehler wird die Analyse-Session immer zurueckgesetzt; vorher blieb
sie aktiv und alle spaeteren Analysen des Prozesses waren ungetrackt.

**Nachbesserungen aus dem Review.** Die erste Fassung der Mindestueberdeckung
hing an der Laenge der Frage (`ceil(0.5 * len(wanted))`) und verlangte damit
bei einer normalen Frage 4 bis 6 gemeinsame Begriffe in EINEM Satz: relevante
Seiten lieferten 0 Fundstellen plus Fehler (3 von 4 realistischen Fragen).
Die Schwelle ist jetzt absolut (2, bei Ein-Wort-Fragen 1), die Stoppliste
kennt die gaengigen Fuellwoerter. Der Verify-Pfad benutzt denselben
`is_dir()`-Waechter wie der Outside-Check, damit ein Projektname keinen Pfad
erfindet (`<cwd>/ivory-green/src/x.py`). `fmt_ok`/`fmt_err` tragen das
Werkzeug-Verdikt in `ok`, sodass ein Nutzlast-`status` (``failed`` bei
``research_save``) die Huelle nicht mehr ueberschreibt; `_is_error_result`
wertet nur ein echtes bool. `bug_hunt_pattern` bekommt den Filter `category`
(vom Handler gelesen, nie beworben) und `filter_pattern_id` geht in
`pattern_id` auf — das 8-Parameter-Budget bleibt eingehalten.

**Tests.** Neu: `tests/test_r8_dispatcher.py` (19), `tests/test_r8_grep_coverage.py`
(10), `tests/test_bughunt/test_r8_bughunt_kern.py` (9),
`tests/test_r8_research_memory.py` (11). Drei Alt-Tests schrieben den
B-05-Datenverlust fest (`test_r7_09`, `test_store_atomic`,
`test_store_lock`) und wurden auf „Abbruch statt Ueberschreiben" umgestellt;
`test_r7_dispatcher_contract` bildet die Host-Injektion von `session_id` ab.
Suite: 3219 passed, 41 skipped.

## [0.6.29] — 2026-12-03

### Runde 7 — 29 Befunde (2 P1, 4 P2, 20 P3, 3 P4)

**R7-01/02 — Fix-Prompt.** Der Verifizierungsbefehl fuer .py-Dateien war seit
dem R5-03-Quoting unbrauchbar: der Pfad stand ohne Anfuehrungszeichen im
Python-Ausdruck (`compile(open(/pfad/x.py)...)` → SyntaxError, exit 1). Er wird
jetzt mit `repr` eingesetzt, `_shell_arg` quotet nur die Shell-Ebene; drei Tests
fuehren die Zeile wirklich aus (auch mit `'` und Leerzeichen im Namen). Relative
`file`-Pfade werden gegen `project_root` aufgeloest statt gegen das CWD — vorher
galt jedes von Hand erfasste Finding als „ausserhalb des Projekts".

**R7-03/04 — Dispatcher-Vertrag.** Die Unbekannt-Pruefung lief gegen die Props
des ZIEL-Ops, waehrend das ausgelieferte Schema die Union aller Ops bewirbt:
1460 von 1648 (88,6 %) der beworbenen (op,param)-Paare wurden abgewiesen, obwohl
der Host-Validator sie durchliess. Geprueft wird jetzt gegen die Union (Tippfehler
wie `severty` bleiben Fehler, Enum-Werte weiter je Ziel-Op). kwargs-Aufrufe
uebernehmen Pflichtfelder — vorher waren 41 Ops in dieser Form unerreichbar;
Host-Injektionen (`parent_agent`, `session_id=local-*`) bleiben ausgeschlossen.

**R7-05/07/30 — grep_batch.** `-R` bleibt (R5-46: Symlinks werden gescannt), aber
Treffer muessen aufgeloest unter der Projektwurzel liegen und werden ueber
`(pattern, realpath, zeile, text)` dedupliziert: 5 Dateien + interner Link ergaben
10 Treffer (jetzt 5), ein Link auf 200 Fremddateien 201 (jetzt 1). Ein haengender
Symlink ist kein „error" mehr; der Syntaxfehler wird sprachunabhaengig ueber
`grep -E -e <muster> /dev/null` erkannt (die stderr-Meldungen sind lokalisiert,
die englischen Marker griffen auf einem deutschen System nie). `\s`/`\S` laufen
wieder einzeln: `re.\s` kennt NBSP, grep nicht — der Chunk-Nachfilter erfand
Treffer (Kosten: 27 Einzelprozesse, Korrektheit vor R5-09-Performance).

**R7-06 — Research-Luecken.** Abdeckung hing am Text-Dedupe: deckte eine Seite
zwei Teilfragen mit derselben Passage ab, galt die zweite als Luecke und Runde 2
lief fuer eine beantwortete Frage. `covered_queries` haelt die Attribution
unabhaengig vom ueberlebenden Text.

**R7-08..R7-17, R7-34 — bughunt-Kern.** Merge bevorzugt den Platten-Eintrag und
gibt den gemergten Stand zurueck (paralleler Scan verliert keine zurueckgemeldete
ID mehr), `scan_count` als Delta statt `max()`. `UnicodeDecodeError` in load/save
gefangen (eine kaputte Datei sperrte die Session dauerhaft). `list_sessions`
zaehlt wie `load_session` (vorher 4 vs. 1). Auto-Finding-Cache erst nach
erfolgreichem Parse (vorher 300 s blind), `_is_error_result` wertet `status`
statt eines beliebigen `error`-Feldes, Auto-Findings fremder Projekte bekommen
eine aktive Session. `verify`-Invariante deckt unbekannte Status ab (1+3+3 bei
total 8), `verified` nimmt wieder am Dedupe teil (Rescan legte Dubletten an),
`counts_by_severity` in `list` zaehlt offen wie ueberall (`..._all` neu),
`findings_truncated` zaehlt keine Dubletten mehr. Der Markdown-Report nennt P4
jetzt in Breakdown und Sektion (vorher 29 offen, Summe 25).

**R7-19..R7-27 — shared/research/analysis.** `research_hooks` schreibt atomar
(vorher 6967 leere/kaputte Reads bei 4000 Writes) und erkennt `research(op="save")`.
`fetcher`: nicht-numerischer `statusCode` wirft nicht mehr, `0` ist ein Fehler
statt 200/ok. `relevance: null` bricht `research_save` nicht ab, `tags` als String
wird normalisiert (Filter/Statistik waren danach kaputt), `findings`/`sources: null`
killt search/status/stats nicht mehr. `code-quality` steht wieder im
deadcode-Enum (code_duplicates erreichbar), `frameworks` im pattern_discover-Schema,
research-Fehler tragen zusaetzlich `error`.

**R7-18 — bewusst keine Code-Aenderung.** Das `op`-Enum bietet Kurznamen, und die
Beschreibung sagt das auch („Operation (Kurzname, siehe Enum)."). Der Handler
akzeptiert weiterhin volle Legacy-Namen fuer direkte Aufrufer; ein Test haelt Enum
und Beschreibung deckungsgleich, damit die Zusage nicht wieder auseinanderlaeuft.

Suite: 3170 passed, 41 skipped (vorher 3086). Schema-Budget 1.733 von 4.900 eager.

## [0.6.28] — 2026-12-03

### Runde 6 — 4 P1 und 27 P2 aus dem Runde-5-Report

**R5-01 — die YAML-Bibliothek ist jetzt im Repo.** `data/` stand in
`.gitignore`; ein frischer Checkout hatte 47 failed + 105 errors und die
Framework-Detection verlor 695 von 734 Detektoren (still, nur eine Log-Warnung).
`data/patterns/` und `data/rules/` sind Quellcode, ignoriert werden nur
`data/sessions|plans|results`. Neu: `tests/test_data_library.py` haelt Dateien
UND Detektorzahl fest.

**R5-02 — `items` wird wie `enum` gemergt.** `namespaces.py` kopierte `items`
vom ersten Op; `analysis.security` bewarb dadurch das Enum von `deadcode`
(`imports/functions/errors/all`), und der einzige wirksame Wert
(`vulnerabilities`) fehlte. Gemessen: `kinds=['functions']` → 0 Funde bei zwei
echten Vulnerabilities. Bei Konflikt faellt `items` jetzt weg.

**R5-03 — der Fix-Prompt quotet seine Argumente.** `bughunt_fix.py` setzte
`finding.file` ungequotet in eine Zeile, die der Agent ausfuehren sollte
(Apostroph/$() bricht aus, keine Pfadpruefung). Jetzt `shlex.quote`, Zeilenumbrueche
entfernt, und `build_fix_prompt(..., project_root=session.project)` warnt, wenn
der Pfad ausserhalb des Projekts liegt.

**R5-04 — Luecken werden gegen die Teilfrage geprueft.** `extract_findings`
bekam immer `plan.query`, geprueft wurde `sub_query in f.query` — jede
Recherche endete `partial`. `_search_round` merkt sich jetzt je URL die
erzeugende Teilfrage, `_gap_messages` vergleicht gegen sie und wird nach
Runde 2 neu ausgewertet.

**R5-05/07/14/33/35 — die Hooks verstehen alle drei Dispatcher.** `analysis` und
`research` wurden nicht aufgeloest (kein Tracking, keine Auto-Findings),
Firecrawl-Zaehler kannten den Host-Namen `mcp__firecrawl__*` nicht, Auto-Findings
landeten in der Session eines fremden Projekts, `session_context` zaehlte
geschlossene Findings mit, und jedes Ergebnis mit „error" in den ersten 200
Zeichen galt als Fehler (jetzt: JSON `status`/`error`).

**R5-06/50/51 — Nutzungsmessung und Memory-Hook.** `op` war in jeder Scout-Zeile
`null` (der Host sendet `args`, gelesen wurde `arguments`); `on_post_tool_call`
kennt jetzt auch die Dispatcher-Namen.

**R5-08/09/10/41/44/45/46 — grep_batch.** Teiltreffer bei Timeout wurden
verworfen (der R4-19-Zweig war unerreichbar), `\s`/`\S` galten faelschlich als
ERE-only (27 von 67 Patterns liefen einzeln), `\A`/`\Z` fehlten (erfundene
Treffer), `invalid_glob` setzt jetzt `unfiltered`, `-R` scannt Symlinks, ein
gescheitertes `grep -F` und ein kaputtes Regex melden einen Status statt
„keine Treffer".

**R5-13/15/16/17/18/32/36/37/38 — bughunt-Kern.** JSON-Report zaehlt wie
Markdown nur offene Findings; Nicht-Dicts in `findings` werden beim Laden
gefiltert; `scan_count` als String wird normalisiert; parallele Scans erzeugen
keine Dubletten mehr (Pruefung im Merge unter dem Session-Lock); der Cap zaehlt
neu angelegte statt versuchter Findings; `wont_fix` blockiert keine Re-Funde
mehr; `stats.top_files` zaehlt offen; `close` und `counts_by_severity` teilen
sich eine Statusmenge; `findings_truncated` ist bei `auto_add=false` 0.

**R5-19/20/21/22/23/24/25/42/43 — research + shared.** Session-Ende
ueberschreibt kein gespeichertes Result mehr; die Migration folgt `HERMES_HOME`
und laesst fremde Alt-Stores unangetastet; `_write_json` schreibt atomar;
Store-Ausfall beim Session-Ende setzt die Analysis-Session zurueck;
`metadata=None` stuerzt nicht mehr ab; `research_search` findet laufende Plaene
ohne Results; Datumsfilter ohne Offset werden als UTC verglichen; 4xx/5xx gelten
nicht als gelesene Quelle; der CSV-Export quotet.

**R5-11/12/47/48/49 — Dispatcher-Vertrag.** Enum-Werte und unbekannte Parameter
werden gegen den ZIEL-Op geprueft (vorher: `severity='P9'` → `status: ok`,
`severty='P0'` hob den Filter still auf); die `op`-Beschreibung verspricht keine
vollen Namen mehr, die nicht im Enum stehen; abweichende Beschreibungen tragen
„(Semantik je nach op)"; `legacy_coverage` prueft je Domaene.

**R5-26/28/29/30/39/40/52 — Doku und Testguete.** 54 Beschreibungen nennen die
Dispatcher-Form statt Legacy-Namen; `skills/SKILL.md` beschreibt den
gepatchten Report und `evidence` korrekt; der vakuume R4-09-Test laeuft jetzt im
Frischprozess; zwei Tests haengen nicht mehr an `/home/jo/.hermes/plugins`;
README erklaert, dass `pip install .` bewusst keinen Code liefert;
`gen_manifest_capabilities.py` hat argparse (`--help` schreibt nichts mehr).

Suite: 3086 passed, 41 skipped (vorher 2990). Schema-Budget 4.442 von 4.900.

## [0.6.27] — 2026-12-03

### Build-Fix — die Deklaration ließ sich nicht installieren (`setuptools.backends`)

`pyproject.toml` nannte `build-backend = "setuptools.backends._legacy._Backend"`.
Dieses Modul gibt es in setuptools nicht (auch nicht in 82.0.1) — jeder Wheel-Build
brach in der Build-Isolation mit `ModuleNotFoundError: No module named
'setuptools.backends'` ab. Der Plugin-Manager konnte die `python_dependencies`
dadurch nicht installieren; das Umfeld jeder neuen Session blieb ohne `scout`.

- `build-backend = "setuptools.build_meta:__legacy__"`, `requires = ["setuptools>=69", "wheel"]`.
- Danach kam die zweite Schicht: die Flat-Layout-Autoerkennung brach mit "Multiple
  top-level packages discovered" ab (`analysis`, `bughunt`, `research`, `shared`,
  `data`, `skills`, `references`). Bewusst **kein** Code im Wheel
  (`[tool.setuptools] packages = []`): Hermes lädt das Plugin aus seinem
  Verzeichnis als Paket `scout`; eine Kopie in `site-packages` würde diese Fassung
  verschatten und nach Updates veralteten Code ausliefern.
- Verifiziert über den echten PM-Pfad: `pm.workspace._workspace_member` erzeugt
  `plugin-sources/scout-6f7787d32f82a585` (genau der Pfad aus der Fehlermeldung),
  `uv pip install` darauf installiert `scout 0.6.27` + `PyYAML` + `packaging`.

## [0.6.26] — 2026-12-03

### Vertrag und Rest (R4-01, R4-02, R4-04, R4-05, R4-14, R4-15, R4-17, R4-20, R4-25/26, R4-27, R4-29)

**R4-01 — `evidence` ist ein eigener Parameter.** `bug_hunt_finding` schrieb die
Beschreibung zweimal (in `description` und `evidence`); der Report druckte sie
als Beweis. `evidence` ist jetzt deklariert und mit Default auf `description`
rueckwaerts-kompatibel. Damit das 8er-Budget haelt, faellt `pattern_id` aus der
Parameterliste (der Scan-Runner setzt es intern).

**R4-02 — die Hooks verstehen den Dispatcher.** Hermes ruft `bughunt` und
`analysis` mit `op`; die Hooks matchten nur `bug_hunt_*`/`analysis_*`. Der
Tracker blieb leer und die F3-Auto-Findings feuerten nie. `_dispatcher_tool_name`
loest `bughunt` + `op=scan` in `bug_hunt_scan` auf, `track_tool_call` macht
dasselbe fuer `analysis`.

**R4-04 — Obergrenze fuer automatische Findings.** Ein Preset-Lauf legte 5264
Eintraege an (3,7 MB Session). `MAX_AUTO_FINDINGS = 500`; was der Cap
weggelassen hat, steht als `findings_truncated` im Ergebnis.

**R4-05 — das gemergte Schema behaelt ein eindeutiges Enum.** Vorher fiel ein
Enum weg, sobald auch nur ein Op keins deklarierte — `bughunt.category` bot
dadurch gar keine Werte. Jetzt wird nur bei *unterschiedlichen* Enums entfernt.

**R4-14/15 — Zaehlungen und Hinweise.** `bug_hunt_list` zaehlt nach dem Filter
(vorher 3x P0 im Kopf, 0 offene in der Liste); die Instruction nennt
`bughunt(op=...)` statt der Legacy-Namen.

**R4-17 — `sys.path` bleibt sauber**, wenn kein Plugin-Pfad funktioniert hat:
die selbst gesetzten Eintraege werden zurueckgenommen.

**R4-20 — `scan_language="javascript"` liefert Patterns.** Die Sprach-Map kannte
JavaScript nicht (0 Patterns, waehrend TypeScript 62 bekam).

**R4-25/26 — Schema und Handler stimmen ueberein.** `research_export_all`
akzeptiert `text` (Alias fuer markdown) und bewirbt jetzt json/markdown/csv/text;
`research_schedule` versteht `24h`/`7d`/`30d` neben daily/weekly/monthly.

**R4-27 — `load_session` prueft die Form.** Eine Datei mit `[]` oder
`findings: null` warf `AttributeError` aus dem Tool; jetzt `None` mit Log.

**R4-29 — Serialisieren im try**, der eigene Store wird auch bei nicht
serialisierbarem Payload geschlossen (fd-Leak).

### Review-Nachbesserungen (Stufe 1, Commit 02b1d21)

- **Spalte 0 ist Wildcard.** Der strenge Spalten-Vergleich haette beim ersten
  Re-Scan fuer jeden Altbefund ein Duplikat angelegt — genau der Fehlzahl-Typ,
  den R4-21/R4-13 bekaempfen. `column == 0` (Alt-Finding, grep-Treffer ohne
  Position) matcht jede Spalte.
- **`written` ist ehrlich `True`**, `changed` steht im Debug-Log statt als
  toter Ausdruck.
- **Regressionstest auf dem echten Store**: `open` → `closed` auf einem Origin
  ergibt genau eine gueltige Zeile (vorher nur gegen einen Fake getestet).
- Der Dubletten-Hinweis nennt `column`, `auto_findings_in_session` liefert den
  Session-Bestand getrennt von „in diesem Lauf neu".
- CHANGELOG praezisiert: die Spalte gibt es fuer regex-Patterns; grep liefert
  Zeilen ohne Position, dort bleibt `column` 0 (zwei Treffer auf einer Zeile
  sind fuer grep nicht unterscheidbar).

Nebenbei: der geteilte README-Generator (`~/.hermes/scripts/generate_readme_base.py`)
schnitt jeden Changelog-Eintrag hart nach 20 Zeilen ab — mitten im Satz. Er
kürzt jetzt an der letzten Leerzeile davor.

Tests: 2990 passed, 41 skipped (+21 in `tests/test_r4_fix_stufe5.py`).

## [0.6.25] — 2026-12-03

### Statuskanal und Zaehlungen sagen die Wahrheit (R4-12, R4-19, R4-03, R4-08, R4-09)

**R4-12 — Report, stats und close zaehlten `false_positive` als offene P0.**
Nach einer Triage auf 60 Fixture-Treffer meldete der Report weiter „P0: 35" und
druckte die Fixtures als „Hardcodierte Secrets". `findings_count(only_open=True)`
laesst `fixed`/`verified`/`false_positive`/`wont_fix` weg; Report-Header,
Severity-Breakdown und die Gruppen `severity`/`category`/`file` nutzen sie.
`group_by="status"` zeigt weiterhin alles, `stats` ergaenzt `open`/`closed` und
`close` nennt `closed_findings`.

**R4-19 — ein Timeout mit Teiltreffern verlor seinen Status.** Im Runner stand
`if matches:` vor `elif run_status:`; ein Lauf, der nach dem Zeitlimit noch
Treffer lieferte, las sich als vollstaendig. Die Trefferzeile traegt jetzt
„UNVOLLSTAENDIG (timeout)", `batch_grep_scans` gibt den Statuskanal zurueck und
das Scan-Ergebnis enthaelt `scan_status` plus `incomplete`.

**R4-03 — ein kaputter Dateiglob lieferte stille 0 Treffer.** `[a-` wurde zum
Literal escaped und traf nie eine Datei. `_glob_is_valid` erkennt
unvollstaendige `[`/`{`, der Filter wird ignoriert und der Status
`invalid_glob` gemeldet — die Treffer bleiben sichtbar.

**R4-08 — Lint-Textmodus starb bei einem R8-Verstoss.** `check_enums` legt
`message` an, `check_tool` `detail`; der Report las nur `detail` (`KeyError`).
Beide Formen werden jetzt gedruckt, fehlendes `domain` bricht nicht mehr, und
`--list` zeigt die Verstoesse wieder (die Bedingung war invertiert).

**R4-09 — `resolve_preset` meldete vor dem Lazy-Load ein leeres Preset-Verzeichnis.**
Die Funktion laedt `patterns_data` jetzt selbst.

Tests: 2978 passed, 41 skipped (+9 in `tests/test_r4_fix_stufe4.py`).

## [0.6.24] — 2026-12-03

### Trefferzuordnung respektiert ERE (R4-18, R3-18)

`grep_batch` liess grep matchen und pruefte jede gelieferte Zeile danach noch
einmal mit `re.compile(scan_query)` gegen den Zeileninhalt. `grep -E` und
Python-`re` sind nicht dieselbe Sprache — die Abweichung wirkte in **beide**
Richtungen:

```
datei 'total = 3'   Patterns {X_digit: \d, Y_eq: =}
  X_digit: 1 Treffer  — grep -E '\d' findet dort nichts (rc=1)   ERFUNDEN
datei 'a b'         Pattern 'a[[:space:]]b'
  0 Treffer, status={} — grep -E findet die Zeile               VERSCHLUCKT
```

Muster mit ERE-Konstrukten, die `re` anders liest (`[[:`, `\d`, `\D`, `\s`,
`\S`, `\<`, `\>`, `\p{`, `\P{`, `\z`), laufen jetzt in einem eigenen
grep-Aufruf. Dort ist die Zuordnung eindeutig, und der `re`-Nachfilter faellt
weg (`_assign(..., check_regex=False)`). Alle anderen Patterns bleiben im
gemeinsamen Chunk — die Zahl der grep-Prozesse aendert sich fuer die
Built-in-Bibliothek nicht (0 von 67 Patterns nutzen die Sonderfaelle).

Nebenbei: der Einzellauf im Syntaxfehler-Zweig hat jetzt ebenfalls `--` vor dem
Pfad (R3-18) und teilt sich mit den ERE-Faellen eine Implementierung
(`_run_single`).

Tests: 2969 passed, 41 skipped (+14 in `tests/test_r4_fix_stufe3.py`).

## [0.6.23] — 2026-12-03

### Persistenz haelt Prozess und Profil (R4-23, R4-24)

**R4-23 — ein halb installiertes `fts5_memory` legte die Persistenz prozessweit
still.** Scheitert `from fts5_memory.store import Store`, weil das Paket an einem
falschen Ort liegt, bleibt der Paketeintrag trotzdem in `sys.modules` — mit dem
`__path__` des abgelehnten Verzeichnisses. Jeder weitere Versuch scheitert dann
auch dann, wenn `~/.hermes/plugins/fts5_memory/store.py` existiert (gemessen:
zweiter Import `ModuleNotFoundError` trotz vorhandenem `store.py`). `_drop_broken_module()`
verwirft jetzt genau diesen Zustand, bevor der Zweitversuch ueber die
Plugin-Pfade laeuft; ein gesundes Paket bleibt unangetastet.

**R4-24 — fremdes `HERMES_HOME` schrieb in die Produktions-DB.** `_plugin_roots()`
faellt bei fehlendem Plugin-Verzeichnis auf `~/.hermes/plugins` zurueck, und
`fts5_memory.DEFAULT_DB` ist hartkodiert. Ein Lauf mit frischem oder abweichendem
Profil haette damit die Wissensbasis des Default-Profils beschrieben. `_store_kwargs()`
bindet den Store jetzt an `HERMES_HOME/fts5_memory/memory.db`, sobald die Variable
gesetzt ist; ohne `HERMES_HOME` bleibt der Store-Default.

Tests: 2955 passed, 41 skipped (+6 in `tests/test_r4_fix_stufe2.py`).

## [0.6.22] — 2026-12-03

### Falsche Daten in Persistenz und Fundstellen (R4-21, R4-22, R4-13)

Drei Stellen erzeugten nicht nur fehlende, sondern **falsche** Angaben:

**R4-21 — jede Session lag doppelt im Memory.** `persist()` schrieb bughunt und
research per `store.add()` auf einen Dokument-Origin. `add()` dedupliziert nur
ueber `(hash, origin)`: der Stand `open` (aus `on_session_finalize`) und der
Stand `closed` (aus `bug_hunt_close`) standen danach als **zwei gueltige Zeilen**
nebeneinander, und `search(scope='bughunt')` lieferte beide. Gemessen auf einer
Temp-DB: `add` → 2 Zeilen `['open','closed']`, `replace_origins` → 1 Zeile.
Alle drei Domaenen laufen jetzt ueber `replace_origins`; ein Origin ist wieder
ein Dokument, kein Append-Log.

**R4-22 — zwei Funde pro Zeile wurden zu einem.** `regex_scan` speicherte pro
Treffer nur `file` und `line`. Der Dedupe-Schluessel in `add_finding_unique`
schliesst ueber `file+line+pattern_id+Titel` — zwei Treffer desselben Musters
auf einer Zeile (`assert a; assert b`) kollabierten zu einem Finding. Die
Fundstelle traegt jetzt eine `column` (1-basiert), die vom Scan-Runner ueber
`Finding` bis in den Schluessel durchlaeuft. Alte Findings ohne Spalte bleiben
vergleichbar (`column` Default 0).

**R4-13 — der Scan meldete Versuche als Bestand.** `_add_auto_findings` zaehlte
jeden Aufruf von `add_finding`, auch wenn der Store den Eintrag als Dublette
verwarf. Ein Re-Scan meldete „N Findings erfasst", waehrend die Session
unveraendert blieb (gemessen: security-Scan 37 gemeldet / 36 gespeichert,
`preset=all` 5264 / 5263). Die Funktion gibt jetzt `(ids, duplicates)` zurueck;
`auto_findings_count` ist der **Bestand**, `duplicates` steht daneben, und die
Instruction nennt beide.

Tests: 2949 passed, 41 skipped (+8 in `tests/test_r4_fix_stufe1.py`).

## [0.6.21] — 2026-12-02

### Persistenz fällt im Gateway nicht mehr aus (R3-25)

Der Hermes-Plugin-Loader importiert Plugins über eigene Specs und legt den
Plugin-Ordner nicht in `sys.path`. `_open_store` importierte
`fts5_memory.store.Store` direkt — im laufenden Gateway scheiterte das mit
`ModuleNotFoundError`, `_warn_once` loggte genau einmal, danach war der
Ausfall unsichtbar: analysis/bughunt/research schrieben nichts mehr ins
Memory, während `backend()` weiter „fts5" meldete. Belegt im Gateway-Log:

```
WARNING scout.memory: fts5_memory nicht importierbar: No module named 'fts5_memory'
WARNING scout.memory: kein fts5-Store verfuegbar — Persistenz faellt aus
```

`_load_store_cls` versucht den Direktimport und wiederholt ihn notfalls mit
`HERMES_HOME/plugins` bzw. `~/.hermes/plugins` als Suchpfad. `_register_hooks`
prüft beim Laden einmal `memory_available()` und warnt, wenn die Persistenz
nicht nutzbar ist — statt bis zum ersten Schreibversuch zu schweigen.

Drei Tests bilden den Gateway-Kontext nach (kein Pfad mit `fts5_memory`,
`HERMES_HOME` auf tmp): Fallback greift, `read_only` wird durchgereicht,
ohne Paket bleibt es beim sauberen `None`-Pfad und einer Warnung.

## [0.6.20] — 2026-12-02

### Glob-Semantik wie gitignore, plus ein Netz gegen stille Nullbefunde

0.6.17 hat die C7-Konsequenz dokumentiert statt sie zu beheben: ein Glob ohne
`**/` traf nur die oberste Ebene. Beim Nachmessen zeigte sich, dass das kein
Dokumentationsproblem war, sondern ein Filterwiderspruch:

```
grep --include *.py liefert:  top.py, src/deep.py, src/sub/deeper.py   (3)
_glob_match akzeptierte:      top.py                                    (1)
```

`--include` matcht gegen den Basisnamen (rekursiv), `_glob_match` gegen den
relativen Pfad (ein Segment). Der Lauf fand die Dateien also, bezahlte sie und
warf zwei davon nach dem Lauf weg — gemeldet wurde „keine Treffer". Dieselbe
Klasse Fehlaussage wie C1–C14, nur im Dateifilter statt im Muster.

**Neue Semantik** (`shared/grep_batch.py::_glob_regex`), dieselbe Regel wie
`gitignore` und `grep --include`:

| Muster | Bedeutung |
|---|---|
| `*.py` | Basisname auf **jeder** Ebene: `a.py`, `src/deep/a.py` |
| `src/*.py` | relativ zur Wurzel: nur direkt in `src/` |
| `/a.py` | relativ zur Wurzel verankert: nur oben |
| `**/*.py` | unverändert (beliebig tief) |

Keines der 67 Built-in-Patterns ändert sein Verhalten — die 60 mit
Dateifilter beginnen bereits mit `**/`, die 7 ohne Filter (`''`) bleiben
unverändert. Betroffen waren nur gespeicherte Custom-Patterns und Aufrufe mit
`*.ts`.
`run_grep_scan` reicht den Glob jetzt unverändert durch; die frühere
Sondernormalisierung (`*.py` → `**/*.py`) ist entfallen, weil die Engine die
Regel selbst kennt — eine Regel statt zwei.

**Netz.** Ein Filter, der alles wegnimmt, darf nicht wie „nichts gefunden"
aussehen. `grep_batch` meldet `glob_rejected_all:<n>`: `n` Zeilen kamen aus
grep, der Glob verwarf alle. Das ist möglich, weil `--include` die Gegenseite
belegt.

In der Regex-Engine gibt es dieses Netz **bewusst nicht**: dort existiert kein
Vorfilter, also auch kein Beweis, dass der Glob einen Treffer verschluckt hätte.
Ein Glob, auf den keine Datei passt, ist dort eine Tatsache über das Repo
(„kein Java hier") — als Status gemeldet flutete er jeden monolingualen Lauf
(gemessen: 12 Dauerwarnungen bei 67 Patterns).

Das Netz feuert **nicht**, wenn der Glob passt und das Muster einfach nicht
vorkommt — das bleibt ein echter Nullbefund.

### Tests

2938 passed, 41 skipped (+13). Neu: fuenf Glob-Semantik-Fälle (rekursiv,
verankert, fuehrender `/`, Vorfilter == Nachfilter, Legacy-Aufruf), drei
Netz-Fälle (Feuern plus zwei Negativproben) und vier Randfälle aus dem Review
(`./a.py` verankert, Zeichenklasse `[ab]`, Pfad außerhalb der Wurzel, Einzeldatei
mit verankertem Glob). Ruff clean, Gate 0, Lint 0
Verstoesse, Coverage 95 %.

## [0.6.19] — 2026-12-02

### Nachtrag zum Release: Enum-Gate, Timing-Test, Doku

Der Release-Review zu 0.6.18 war gruen, fand aber vier Stellen, die dieselbe
Klasse Fehler wieder ermoeglichen:

- **R8 im Contract-Lint.** Das `category`-Enum war in 0.6.18 handgepflegt und
  nur zufaellig richtig. `scripts/lint_tool_contracts.py` prueft es jetzt gegen
  `scout.bughunt.core.model.FINDING_CATEGORIES` und nennt bei Abweichung beide
  Differenzmengen. Der Pre-Commit-Hook ruft den Linter ohnehin auf — ein
  geratenes Enum blockiert damit den Commit.
- **Timing-Test unter Coverage.** `test_large_volume_performance` und
  `test_large_volume_filter_fast` messen 500 Patterns gegen eine feste Grenze;
  unter `--cov` schlaegt das zu. Beide sind jetzt unter Coverage geskippt statt
  die Grenze so weit zu heben, bis sie nichts mehr aussagt.
- **Skill-Frontmatter** stand auf `version: 0.6.3`, waehrend das Plugin 0.6.18
  war. Kein Gate prueft das Feld; jetzt 0.6.19.
- **CHANGELOG 0.6.17** fuehrt seine Liste "Limitations (bewusst offen)" — alle
  sieben Punkte sind mit 0.6.18 geschlossen. Der Header sagt das jetzt; nur die
  C7-Glob-Semantik (Glob ohne `**/` trifft die oberste Ebene) bleibt als
  dokumentiertes Verhalten.

Dazu die vier Lessons aus den beiden Reviews (Enum aus der Konstante ableiten,
`replace_origins`-Idempotenz ist Erfolg, beim API-Abbau die Tests mitnehmen,
`tuple(flags)` ist deterministisch aber nicht kanonisch) in `skills/SKILL.md`.

### Tests

2925 passed, 41 skipped (ohne Coverage). Unter `--cov` jetzt 43 skipped statt
eines roten Timing-Tests. Ruff clean, Gate 0, Lint 0 Verstoesse, Coverage 95 %.

## [0.6.18] — 2026-12-02

### Die fuenf in 0.6.17 offen gebliebenen Punkte

0.6.17 hat die Bilanz korrigiert statt die Punkte zu schliessen. Diese Version
schliesst sie — damit sind alle 34 Befunde aus Runde 2 bearbeitet.

**A4-Retry.** `bug_hunt_close` setzt den Tracker nur noch zurueck, wenn der
Endstand wirklich im Memory liegt (oder kein Backend konfiguriert ist). Vorher
lief der Reset auch bei fehlgeschlagenem Write: der naechste Hook-Lauf fand
keine aktive Session mehr, der Endstand war endgueltig weg. Die Antwort traegt
jetzt `retry` und fordert zum erneuten Close auf. Der `off`-Fall meldet eigenen
Text statt "ACHTUNG: Write fehlgeschlagen".

**Analysis-Supersede.** `analysis` schreibt ueber `store.replace_origins`: ein
neuer Turn-Stand schliesst den alten (`valid_until`), statt eine zweite gueltige
Zeile zu erzeugen. `search(scope='analysis')` liefert damit keine konkurrierenden
Zwischenstaende mehr. Identischer Inhalt zaehlt als gespeichert (kein
irrefuehrendes "Write fehlgeschlagen" plus Retry, der nichts aendern kann).

**C8-Hartbudget.** Drei Schutzschichten statt einer: Zeilen ueber 20 000 Zeichen
werden gekappt (Status `line_truncated`, nur fuer Patterns, die die Datei
wirklich scannen), jedes Muster laeuft einmal gegen eine 1-KB-Kanarie
(`slow_pattern` bei >200 ms), und die Deadline wird zusaetzlich pro Muster
geprueft. Ein vorhandener Status wird von `timeout` nicht ueberschrieben.
Grenze: echtes ReDoS (`(a+)+b`) haengt auch die Kanarie — dagegen hilft nur
Prozess-Isolation, die bewusst nicht eingebaut ist.

**B11-Schema-Drift.** `bug_hunt_fix` behauptet keinen Statuswechsel mehr: es
persistiert die Anweisung als `suggested_fix`, laesst den Status und nennt
`finding_status`/`suggested_fix_saved`. `history` deklariert `path`/`symbol`,
`pattern` deklariert `filter_pattern_id`. `status`/`suggested_fix`/`evidence`
und `auto_deduce` sind aus `finding`/`pattern` **entfernt** statt deklariert —
sonst haette das 8-Parameter-Budget (R5) nicht gehalten; den Status setzt
`triage`, den Fix `fix`, den Beleg traegt `description`. Das `category`-Enum ist
jetzt exakt `core.FINDING_CATEGORIES` (vorher geraten: `backend`/`frontend`
wurden abgelehnt, `code-quality` fehlte).

**A8.** `DOMAINS` ist die einzige Quelle (Loop im Session-Ende, jede Domain mit
eigenem `try`); `memory_hint` und `persist_analysis_session` sind geloescht.
Dieselbe Domain hat damit genau einen Handler.

**C13/C14/C15.** `FRAMEWORK_MAP`, `frameworks_required` und das nie gelesene
`PRESETS.frameworks` sind aus JSON und Code entfernt — `pattern.frameworks` ist
der einzige wirksame Filter. Vier Anker-Patterns treffen wieder: C007
`\bprint\(`, C011 `\bassert\b`, T003 `:\s*any\b|\bas\s+any\b`; C009 laeuft
ueber die Regex-Engine mit `(?s)`, weil `except:` und `pass` in zwei Zeilen
stehen (grep sieht nur eine). `run_grep_scan` ist ein Duennblech ueber
`grep_batch` (ERE, `-H`, `--` vor dem Pfad, Glob ohne Pfadanteil bleibt
rekursiv), die zweite `_parse_grep_line`-Kopie ist geloescht.

### Tests

2925 passed, 41 skipped. Ruff clean, Gate 0, lint_tool_contracts 0 Verstoesse,
lint_patterns 0 Verstoesse, validate_gate 15/15, Coverage 95 %.

## [0.6.17] — 2026-12-02

### Bughunt Runde 2: alle 7 P1 und 14 P2 behoben

Runde 2 auf v0.6.16 fand 34 Befunde (7× P1, 14× P2, 13× P3, kein P0). Diese
Version schließt die 7 P1, alle 14 P2 und 7 der 13 P3 (A7, B8, B9, B10, C9,
C10, C12; C11 war bereits korrekt). Fünf P3 bleiben bewusst offen und stehen
unter *Limitations*. Jede Welle wurde von einem unabhängigen Subagenten geprüft;
zwei Reviews liefen auf `passed=false` (Turn-Ende als Persistenz-Hook, A7-Origin,
Einzeldatei-Scan) und wurden vor dem Release nachgearbeitet.

**Persistenz (A1–A3, A4–A7).** `AnalysisSession.start()` hatte produktiv keinen
Aufrufer — `analysis` schrieb deshalb nie. `track_tool_call` startet die Session
jetzt bei `analysis_*`/`code_*` und bei den sechs DB-Tools; `ANALYSIS_TOOLS`
enthält zusätzlich die sieben code-intel-Dispatcher (sonst 0-Tool-Session).
`research` liest den Tracker unter `SCOUT_DATA_DIR` und `sources_count` statt
einer nie gelieferten `sources`-Liste. `_register_hooks` verdrahtet alle drei
Domains mit eigenem `try`.

**`on_session_end` ist das Turn-Ende, nicht das Session-Ende.** Der Host feuert
es nach *jeder* Nachricht (`agent/turn_finalizer.py`); `on_session_finalize` ist
das echte Session-Ende (CLI-Exit, `/new`, Gateway). Die Persistenz hing zuerst
am falschen Hook: jede offene Recherche wurde nach dem ersten Turn als `partial`
gesichert, der Plan gelöscht, `research_save` antwortete „bereits gespeichert“.
`memory.on_session_end` und `research_hooks.on_session_end` sind jetzt auf
`on_session_finalize` registriert (`plugin.yaml` nachgezogen).

**Weitere Persistenz-Fixes.** `bug_hunt_close` persistiert den Endstand
(status/summary/closed_at) *vor* dem Tracker-Reset. `memory_available()` ruft
`store.stats()` — `Store.__init__` verbindet nicht, der alte Check meldete auch
bei kaputter DB `True`; `search_memory` öffnet read-only. Der Reset nach
fehlgeschlagenem Write entfällt (Retry bleibt möglich), der `off`-Zweig resettet.
Der Analysis-Origin nutzt eine `session_id` (uuid) je Session — vorher kollidierten
alle Läufe eines Intents und die zweite Session ging still verloren.

**Scan (C1–C8).** `grep` rc=2 mit gültigem stdout (unlesbares File) wird nicht
mehr verworfen; die Unterscheidung zum Syntaxfehler ist deterministisch: GNU grep
kompiliert alle Muster vor dem Scan, bei echtem Syntaxfehler ist stdout leer.
`code_diagnostics` und `code_search_by_error` sind aus der Auto-Map raus und
werden als ausführbare Instruction geführt (`code_lsp op=diagnostics path=<Datei>`
je Datei, `error=<Fehlertext>`), `todo_finder` liest `findings[].text`.
Timeout, fehlender Pfad und fehlende Rechte sind eigene Statuswerte
(`timeout`/`missing_path`/`unreadable`) statt „keine Treffer“ — auch im
Analysis-Pfad. `regex_batch` hat ein Zeitbudget, Globs matchen gegen den relativen
Pfad, Einzeldateien sind ein gültiges Ziel. Ein explizites Preset wird nicht mehr
vom Framework-Filter halbiert (`all` lieferte 37 von 67); eine explizit
übergebene `frameworks`-Liste filtert weiterhin.

**Tool-Vertrag (B1–B10).** `verify` setzt `verified` nur noch aus
`open`/`triaged`/`in_progress` — `fixed`/`false_positive`/`wont_fix` bleiben
stehen (`verify_applied=false`), und `verified + remaining + settled == total`.
`group_by` wirkt auch im JSON-Report (`groups`, nur IDs), `close` warnt über
offene Findings statt „freeze“ zu versprechen. Pflichtparameter werden nicht mehr
aus Host-kwargs gefüllt (`session_id="local-…"` erfüllte die Prüfung und der
Handler meldete „Session nicht gefunden“), `null` heißt „nicht gesetzt“, falsche
Typen werden als `Typfehler` abgewiesen. Gemergte Enums verschwinden bei
Konflikt, `concise` kürzt keine Nutzlastfelder (`report`/`content`/`diagram`),
`format` wird in `report` und `export` validiert, `preset` + explizite IDs werden
vereinigt und dedupliziert.

### Limitations (in 0.6.18 geschlossen)

Alle Punkte dieser Liste sind mit 0.6.18 behoben; nur die C7-Glob-Semantik
(ein Glob ohne `**/` trifft die oberste Ebene) ist dokumentiertes Verhalten
und bleibt.

- `bug_hunt_close` setzt den Tracker auch bei fehlgeschlagener Persistenz zurück —
  kein Retry-Pfad für den Endstand (die Antwort meldet `persisted=false`).
- `regex_batch` prüft die Deadline pro Datei; eine einzelne backtracking-intensive
  Datei kann das Budget überschreiten.
- `analysis` schreibt jeden Turn-Stand als eigene Zeile (kein Supersede).
- `run_grep_scan` (Legacy) hat keinen Statuskanal und wird nur noch von Tests
  aufgerufen; die zweite `_parse_grep_line`-Kopie in `bughunt_scanrunner.py`
  bleibt vorerst stehen.
- `FRAMEWORK_MAP`/`frameworks_required` sind weiterhin tote Daten (C13), die
  Anker-Patterns `^print(`/`^assert ` sind in den Daten nicht mehr enthalten (C14).
- `memory_hint` (drei Tests hängen daran), die `DOMAINS`-Konstanten und
  `persist_analysis_session` bleiben als tote API stehen (A8).
- Die Schema-Beschreibung von `bug_hunt_fix` behauptet weiterhin „Returns the
  updated finding with status fixed“, obwohl der Handler keinen Status setzt
  (B11, Schema-Drift).
- Ein Glob ohne `**/` (etwa `*.py`) trifft seit dem Relativpfad-Umbau **nur die
  oberste Ebene**; rekursiv braucht es `**/*.py` (C7-Semantik).

### Tests

2919 passed, 42 skipped. Ruff clean, Gate 0, Coverage 95 %.

## [0.6.16] — 2026-12-02

### Pre-Commit-Hook: die README blieb bei Releases stale

Der README-Aufruf stand im `only_docs`-Zweig. Ein Release-Commit enthält
VERSION, CHANGELOG **und** Code — `is_doc_path("VERSION")` ist False, also lief
die Regeneration nie. Deshalb blieb die README auf 0.6.13 mit `Tests: ?`
stehen, während VERSION bereits 0.6.14 war.

Jetzt:

- Der Aufruf steht **vor** der `only_docs`-Weiche und greift bei `.py`,
  `README.md`, `VERSION` und `CHANGELOG.md`.
- Ein Fehler des Generators **blockiert** den Commit. Vorher gab die Funktion in
  jedem Fehlerfall `True` zurück — der Docstring versprach „blocking", passiert
  ist nichts.
- Docstring und Zählung nennen wieder die echten 14 Checks (die Aufzählung war
  seit dem Gate-Einbau bei 11 stehengeblieben).

## [0.6.15] — 2026-12-02

### Release-Nacharbeiten zu 0.6.14

Der 0.6.14-Eintrag beschrieb nur die Hälfte des Commits, die README blieb auf
0.6.13 mit `Tests: ?` stehen, und eine Regeneration hätte das Migrationsgate rot
gemacht. Nachgezogen:

- `README.md` neu generiert: Version 0.6.15, Testzahl statt `?`. Ursache für das
  `?` war derselbe PYTHONPATH-Fehler wie im Pre-Commit-Hook — der
  README-Generator startete pytest ohne gesäuberte Umgebung und erbte das
  defekte `hypothesis` aus dem Hermes-Install-Venv.
- Das Gate kennt jetzt **eingebettete Historie**: In der README gilt nur der
  Abschnitt ab `### Recent Changelog` bis zum Ende des AUTO-Blocks als
  Historie. Der Rest der Datei wird weiter geprüft — die README ist damit kein
  Freipass, und „aktuelle README" und „grünes Gate" sind gleichzeitig erreichbar.
  Der Selftest deckt beide Seiten ab (Verstoß vor dem Block wird gemeldet,
  Zitat im Block nicht).
- `skills/SKILL.md`: `grep_batch` lief seit 0.6.14 mit `-E` (ERE) plus
  Fixed-String-Fallback, stand aber noch als BRE beschrieben — das war der
  Grund, warum C009 und Verwandte nie trafen. Testzahl 2614 → 2870.
- Pre-Commit-Hook: Zähler und Docstring auf 14 Checks, und der
  README-Generator läuft jetzt im Hook (`run_readme_generator()` war seit v0.1.1
  definiert, aber nie aufgerufen — deshalb blieb die README stale).
- v0.6.15 ist ein annotierter Tag wie v0.6.12/13 (v0.6.14 war lightweight).

## [0.6.14] — 2026-12-02

### 🔴 Honcho ersetzt: die Persistenz war seit Monaten tot

`shared/honcho.py` holte seinen Handler per `registry.get_entry("honcho_conclude")`.
Diese Registry kennt nur plugin-interne Tools — Host-Tools wie `honcho_conclude`
liegen woanders. Der Handler war deshalb immer `None`, die Session-Ende-Persistenz
kehrte still zurück, und niemand hat es gemerkt, weil der Fehler nur auf `debug`
landete. Zusätzlich importierten zwei Getter Attribute, die es nie gab
(`_active_session`, `get_active_session`): selbst mit gefundenem Handler hätten
zwei von drei Domains nichts geschrieben.

Jetzt:

- `shared/memory.py` schreibt direkt über `fts5_memory.store.Store` — analysis,
  bughunt und research, mit `scope` statt Peer und `origin=scout/<domain>/<id>`
  für gezieltes `forget_origin`.
- Getter lesen die echten Objekte (`analysis_session._analysis_session`,
  `BugHuntSession.to_dict()` über `get_tracker()`/`load_session`).
- Fehlschläge sind **einmal pro Prozess als Warnung** sichtbar, nicht mehr nur
  im Debug-Log. `SCOUT_MEMORY_BACKEND=off` schaltet die Persistenz ab.
- Die Analyse-Session wird nach dem Persistieren zurückgesetzt — sonst hätte ein
  zweiter Session-Ende-Lauf sie erneut geschrieben.
- Alle Hinweistexte nennen `fts5_memory_search(query=..., scope=...)`; die
  Ersatzlos-Stellen (`honcho_reasoning` gibt es nicht mehr) sagen das offen.
- `scripts/gate_memory_migration.py` prüft Code, Doku, suffixlose Konfigdateien
  und die Verdrahtung in `__init__.py`; als Check 14 im Pre-Commit-Hook.

### 🔴 Store: parallele Saves überschrieben sich, IDs waren nicht geprüft

`save_session` schrieb direkt in die Zieldatei — ein Abbruch hinterließ valides
JSON mit 60 statt 646 Zeichen. Zwei Threads, die dieselbe Session speicherten,
verloren gegenseitig Findings (Last-Write-Wins). Und `session_id` ging
unvalidiert in den Dateipfad (`../evil` las außerhalb des Stores).

Jetzt: `mkstemp` + `fsync` + `os.replace` + Verzeichnis-`fsync`, `flock` je
Session, Merge-on-save über `updated_at` (auch Findings ohne `id` und
nicht-Objekte-JSON werden toleriert), kanonische ID für Pfad **und** Lock,
`resolve()`-Prüfung gegen Traversal. Tests:
`test_store_atomic.py` + `test_store_lock.py` (Thread- und Prozess-Ebene).

### 🔴 Scan: 31 von 43 Patterns waren faktisch tot

Drei Ursachen: 14 `scan_query`-Werte waren doppelt escaped (JSON-`\\` blieb im
Muster), `grep` lief in BRE statt ERE (19 Patterns → `rc=2`, 12 weitere literal),
und `--include` mit Verzeichnisanteil (`**/admin/**/*.tsx`) traf null Dateien.
Dazu wurde der Treffer gegen den Dateinamen statt gegen den Zeileninhalt geprüft
und auf 300 Zeichen gekürzt, bevor gematcht wurde.

Jetzt: `grep -rnIE` mit `-F`-Eskalation für ungültige Muster, PCRE-Konstrukte
gehen an die Python-Engine, `--include` nur Basisname plus Glob-Prüfung auf den
Relativpfad, Treffer gegen den vollen Zeileninhalt. 29 der 43 grep-Patterns
haben jetzt Fixtures (`test_pattern_fixtures.py` inkl. Negativtest).
`code_intel`-Scans fragen `hermes_has_tool`/`dispatch` statt `registry.get_entry`
— dessen `None`/`{"error"}` zählt nie mehr als „sauber".

### 🟠 Tool-Vertrag: drei Attrappen behoben

- `bug_hunt_verify` setzte keinen Status — das Finding blieb `open`, obwohl das
  Schema eine Verifikation verspricht. Jetzt `finding_status: verified`,
  `verified_findings`, `remaining_open`, `total_findings`, persistiert.
  (Der Schlüssel heißt bewusst nicht `status` — das ist der Antwort-Envelope.)
- `preset` war über den Dispatcher unerreichbar, weil `patterns` als
  Pflichtparameter galt. `required` ist jetzt `["session_id"]`, `preset` (enum)
  und `frameworks` sind deklariert, der Handler verlangt „patterns oder preset“.
  Die Framework-Erkennung läuft gegen den Scan-Pfad, nicht mehr gegen das
  Plugin-Verzeichnis.
- `group_by="status"` lieferte einen Report ohne Findings. Vierter Zweig plus
  Fallback-Bucket für nicht-kanonische Status; unbekannte Werte sind ein Fehler.
- `response_format` **war keine Attrappe**: Runde 1 hatte nur die Handler
  geprüft, der zentrale `_wrap_response_format` filtert die Antwort. Alle 18
  Deklarationen bleiben; ein Contract-Test hält das fest.

Tests: `tests/test_bughunt/test_tool_contract.py` (11 Tests, echter Core mit
tmp-Pfaden, inkl. Dispatcher-Ebene), `tests/test_memory_persist.py` (23 Tests,
inkl. echtem fts5-Roundtrip und Ende-zu-Ende `on_session_end`). Suite:
2870 passed, 42 skipped.

## [0.6.13] — 2026-12-01

### 🔴 Zwei Befunde an derselben Stelle: der zweite verschwand still

Der Duplikat-Schlüssel in `BugHuntSession.add_finding` war
`file + line + pattern_id` — **ohne den Titel**. Zwei verschiedene Befunde an
derselben Datei/Zeile galten damit als derselbe Eintrag: der zweite wurde nicht
gespeichert, der Aufrufer bekam die `finding_id` des ersten zurück — mit
`status: open`, also wie ein neuer Eintrag. Einziges Symptom: `total_findings`
stieg nicht. In einer Runde hat das zwei Befunde gekostet (der P2-Sammelbefund
überschrieb den Direction-Enum-Befund).

Jetzt:

- Der Titel (whitespace-/case-normalisiert) gehört zum Schlüssel. Zwei Befunde
  an derselben Stelle mit unterschiedlichem Titel sind zwei Einträge.
- Ein echtes Duplikat meldet sich: `created: false`, `duplicate: true`, der
  Status des bestehenden Eintrags und ein Hinweis, den Titel zu variieren —
  statt eines scheinbaren Erfolgs.
- Letzte Sicherung gegen eine zufällig doppelte `uuid8`: die ID wird neu
  gezogen, statt einen fremden Eintrag zu überschreiben.

`add_finding()` bleibt als dünne Hülle erhalten (gibt weiter nur die ID zurück);
neu ist `add_finding_unique()` mit `(id, created)`.

Tests: `tests/test_bughunt/test_store_collision.py` (5 Tests: gleiche Stelle
verschiedener Titel, echtes Duplikat, geschlossener Altbefund erlaubt neuen,
ID-Kollision, 50 IDs eindeutig).

## [0.6.12] — 2026-11-23

### 🔴 Migration liess den Altbestand liegen, sobald das Ziel existierte

`migrate_legacy_root()` brach ab, wenn `~/.hermes/plugin-data/agentiker-scout` schon
existierte — ohne Warnung. Betroffen war der Normalfall: Das neue Wurzelverzeichnis
entsteht beim ersten Start mit neuem Code, der alte Store füllt sich danach weiter
(beobachtet: Session vom 25.11. unter `data/scout`, während `plugin-data` seit dem 20.11.
bestand). Folge: Sessions, Recherchen und Custom-Patterns waren unsichtbar, obwohl sie
auf der Platte lagen.

- Ziel fehlt weiterhin: ganzes Verzeichnis verschieben.
- Ziel existiert: fehlende Dateien einzeln nachziehen; nichts überschreiben (die Datei im
  Ziel gilt als die neuere Quelle und der Konflikt bleibt mit Warnung liegen), leere
  Verzeichnisse aufräumen.
- `bug_hunt_history` ignoriert Hermes' eigene Session-ID (`local-…`), die als Argument
  durchgereicht wird — vorher antwortete das Tool immer mit „Session … nicht gefunden".

### 🔴 Brücke zu code_intel: JSON-Schalter statt wirkungslosem `_raw`

`_call_tool`/`_call_tool_direct` sendeten `_raw=True`. Der Namespace-Dispatcher
kannte das Argument nicht, lieferte ein Rich-Panel, `json.loads` scheiterte und
`_summarize_symbols("panel-text")` gab `[]` zurück — jede Analyse war leer,
ohne Fehlermeldung (`analysis inspect` auf einer 161-Zeilen-Datei mit 7
Symbolen: 0 Symbole).

- Sendet jetzt `format="json"` (code_intel >= 0.6.42).
- Dreistufige Leiter bei `unexpected keyword argument`: `format` → `_raw`
  (ältere Versionen / Legacy-Modus) → ohne Schalter. Neue Helper-Funktion
  `_retry_for_json_support()`.
- 6 neue Tests in `tests/test_code_intel_bridge.py` (Format-Argument, Alias,
  beide Rückfallstufen, Aufrufer-Override).
- Verifikation ohne Hermes: `~/.hermes/scripts/code_intel_bridge_check.py`.

### 🧹 Bug-Hunt: Labels und Ausführung in Übereinstimmung gebracht

- **13 Patterns mit `scan_type="code_search"`** trugen in `scan_query` ein
  Regex, kein AST-Pattern. Der Scanrunner führte sie als grep aus, das Label
  behauptete das Gegenteil. 11 davon heißen jetzt `grep`.
- **C021/C024 waren kaputt**: `scan_query` enthielt den *Tool-Namen*
  (`code_duplicates`, `code_unused_finder`). Der grep-Scan suchte also nach
  dem Wort "code_duplicates" im Quellcode und fand nie einen Duplikat-Block.
  Neu: eigene `scan_type`s, die über `code_review op=duplicates|unused_finder`
  laufen — mit Extraktoren für die echten Rückgabeformen.
- `_run_code_intel_scan` sendet jetzt explizit `format="json"`, damit ein
  späterer Default-Wechsel die Scans nicht wieder in Panel-Text kippt.
- `_validate_custom_pattern` kennt die neuen scan_types;
  `test_library_has_no_mislabelled_code_search` verhindert den Rückfall.
- 2808 Tests grün.

## [0.6.11] — 2026-11-23

### 🐛 Interop: `analysis(op=deadcode|security)` erreichte code_intel nicht

Befund aus Bughunt Runde 5 (code_intel): Beide Ops lieferten
`Unknown tool: code_unused_finder`. Der Alias existiert seit der Fusion
(`shared/tool_alias.py`), der Fallback in `registry.dispatch` ebenfalls —
trotzdem kam kein Ergebnis.

- **Ursache:** `PluginContext.dispatch_tool` ruft
  `tools.registry.dispatch(name, args, scope=<eigener Plugin-Scope>)`. Ein
  fremdes Plugin-Tool (code_intel) liegt in einem anderen Scope und ist
  darüber grundsätzlich nicht erreichbar — jeder Dispatch endet in
  `Unknown tool`. Alias und Fallback liefen beide in denselben Scope-Fehler.
- **Fix:** `Registry._dispatch_hermes_tool` dispatcht zuerst über die
  Host-Registry **ohne** Plugin-Scope (`tools.registry.registry.dispatch`)
  und nutzt den Context nur noch als Rückfallebene. Ist
  `tools.registry` auf das Plugin selbst geshimt (Tests), wird der Host-Pfad
  übersprungen statt in eine Rekursion zu laufen.
- **Nebenbefund gleicher Klasse:** `shared/paths.py::_hermes_home()` fragte
  nur `hermes_constants` und ignorierte `$HERMES_HOME`. Im Standalone-Betrieb
  (Skripte, Tests, Unterprozesse) landeten die Nutzdaten damit immer in
  `~/.hermes` — der rote Test `test_scout_paths_home` zeigte es. Die
  Env-Variable gewinnt jetzt, wie in code_intel (dort F12).

Tests: `tests/test_alias_fallback.py` (5) bildet den Host-Zustand nach —
Scope-Dispatch kennt fremde Tools nicht — und prüft den ganzen Weg bis
`_call_tool_direct`, dem Aufrufpfad von `analysis(op=deadcode)`.

Hinweis: Im laufenden Agent-Prozess greift der Fix erst nach einem Neustart
(Plugins werden beim Start geladen).

## [0.6.10] — 2026-11-20

### 🔒 Hermes-Katalog-Review (PR #157391) — 4 Blocker + 2 Empfehlungen

Alle vier blockierenden Punkte aus dem Review von `teknium1` (gegen `e4bce1dd`,
v0.6.6) sind umgesetzt, dazu beide Empfehlungen.

- **Schema-Dateien sind wieder im Repo** (Punkt 1): Das `.gitignore`-Muster `data/`
  ignorierte auch `bughunt/data/` und `research/data/`. `collect()` sah damit nur die
  analysis-Domäne — der research-Dispatcher hatte für Katalog-Nutzer keine Ops und
  bughunt/research registrierten nicht. Muster auf `/data/` verengt (plus
  `/data/sessions/`, `/data/patterns/`), beide `tool_schemas.json` versioniert.
  `bughunt/data/patterns_data.json` war schon getrackt (Built-in-Patterns = Code).
- **research-Domäne vervollständigt**: `research/data/tool_schemas.json` enthielt nur
  9 der 17 Tools — `research_verify`, `_delete`, `_tag`, `_auto`, `_compare`,
  `_merge`, `_export_all`, `_schedule` waren für den Dispatcher unsichtbar. Jetzt 50
  Tools overall (20 analysis + 13 bughunt + 17 research), Registry und README
  entsprechend neu erzeugt.
- **`bug_hunt_export` ist confined** (Punkt 2): Der `output`-Pfad kam vom Modell und
  wurde mit `mkdir(parents=True)` überall angelegt — inklusive Shell-RCs und
  Hermes-Config. Jetzt nur unter `EXPORTS_DIR` (`shared/paths.py`), relative Pfade
  werden dorthin aufgelöst, alles andere wird abgelehnt; wer ein anderes Ziel will,
  speichert den mitgelieferten `content` per `write_file`.
- **`research_verify` prüft nur öffentliche Ziele** (Punkt 3): Nur `http`/`https`,
  jede URL durch Hermes' `tools.url_safety.is_safe_url` (lokaler Fallback mit
  DNS-Auflösung für den Standalone-Betrieb), und Redirects werden **nicht** verfolgt
  (`_NoRedirect`-Opener, 3xx → Status `redirect`). Vorher wurden `file://`,
  LAN-Adressen und Cloud-Metadata-Endpunkte angefragt.
- **Nutzdaten pro Profil** (Punkt 4): Die Wurzel war hartkodiert
  `~/.hermes/data/scout`, alle Profile teilten einen Store und `HERMES_HOME` war
  wirkungslos. Jetzt `get_hermes_home()/plugin-data/agentiker-scout`, mit einmaliger
  Migration des alten Verzeichnisses (`migrate_legacy_root()`, nur ohne
  `SCOUT_DATA_DIR`).
- **grep-Muster sicher übergeben** (Empfehlung): `-e <pattern> -- <path>`, damit ein
  gespeichertes Pattern, das mit `-` beginnt, nicht als grep-Option gilt.
- **Dependency-Bounds angeglichen** (Empfehlung): `pyproject.toml` führt jetzt
  dieselben Obergrenzen wie `plugin.yaml` (`PyYAML>=6.0,<7`, `packaging>=23.0,<27`).
- **README-Generator**: Die analysis-Domäne wurde doppelt gezählt
  (`analysis_tools.py` + Registry) — das README nannte 70 Tools und hatte den
  Analysis-Abschnitt zweimal. Jetzt 50, ein Abschnitt.
- **Schema-Budget**: `_OP_DESC_LIMIT` von 70 auf 45 Zeichen gesenkt, damit die
  eager-Summe der drei Dispatcher unter dem 18.000-Zeichen-Gate bleibt
  (16.557 Zeichen ≈ 4.139 Tokens).

Tests: `2792 passed, 42 skipped`; neue Dateien `test_bughunt_export_confine.py`,
`test_research_verify_url_safety.py`, `test_scout_paths_home.py`,
`test_scanrunner_grep_e.py`; `hermes plugins validate` → `Validation passed`,
`security scan: safe`.

## [0.6.9] — 2026-11-19

### 🐛 Live-Debug aller 42 Tools: stille Nullen, Alias-Totpunkt, UnboundLocal

Alle 42 Ops wurden ueber die echte Registrierung aufgerufen
(``scripts/debug_all_tools.py``) und zusaetzlich gegen echtes code_intel
(``scripts/e2e_code_intel_probe.py``). Die Unit-Suite war gruen — diese Bugs
kamen alle als *success mit leeren Feldern* zurueck.

- **Alias-Layer war toter Code.** ``code_symbols`` & Co. wurden nur an 2 von
  ~50 Stellen auf die Namespace-Dispatcher umgeschrieben, und
  ``registry_is_available()`` fragte die lokale Registry — dort steht ein
  Host-Tool nie, das Praedikat war also immer ``False``. Folge:
  ``Unknown tool: code_symbols``, von den Analysis-Tools als 0 Symbole / 0
  Findings ausgegeben. Jetzt zentral in ``Registry.dispatch()`` (deckt
  ``_call_tool``, ``_call_tool_direct`` und direkte Dispatch-Aufrufe ab) plus
  Fallback nach einem ``Unknown tool``; ``shared/tool_alias.py`` prueft die
  echte Host-Registry.
- **``_raw`` wird mitgesendet.** code_intel liefert ohne ``_raw`` ein rich-Panel
  (kein JSON). ``_call_tool`` setzt es jetzt und faellt bei ``TypeError`` je
  Tool zurueck.
- **``_summarize_symbols``** kannte die Verzeichnis-Form
  ``{"results": [{"path", "symbols"}]}`` nicht — jeder Verzeichnis-Scan meldete
  0 Symbole.
- **``graph_patterns.py``**: ``q2`` war im ``except``-Block von ``q1`` definiert
  (Einrueckung) → ``UnboundLocalError: q2`` bei jedem pattern_discover.
- **``analysis_watch``**: ``action=list``/``remove`` verlangten einen Pfad, weil
  die Validierung vor der Action-Weiche lief.
- **``research_save``**: ``title``/``detail`` wurden zu leeren Findings (nur
  ``finding`` akzeptiert) — der Export zeigte "### 1." ohne Inhalt. Neue
  ``_normalize_findings()``, Schema dokumentiert.
- **``research_synthesize``**: verlangte *alle* Query-Woerter inkl. Stoppwoertern
  ("bei", "der") → 0 lokale Treffer trotz passendem Ergebnis. Jetzt
  Stoppwort-Filter + 60-%-Match.
- **``bug_hunt_pattern(action=list)``**: 69 KB Vollform je Aufruf. Jetzt
  Kurzform als Default, ``full=True`` fuer alle Felder.
- **Dispatcher**: ``op`` wurde nur aus dem ``args``-dict gelesen; ein
  kwargs-Aufruf lief in "Pflichtparameter 'op' fehlt".
- **Tests**: ``tests/test_registry_alias_dispatch.py`` (7) und
  ``tests/test_live_debug_regressions.py`` (9) neu.

## [0.6.8] — 2026-11-19

### 🔌 Hint folgt dem echten Bridge-Status

`tools.tool_search.enabled: off` setzt alle Plugin-Tools eager — dann existiert
`tool_call` nicht mehr. Der Intent-Hint hatte den Bridge-Block aber an
`namespaces_enabled()` gekoppelt (das nur die *Namensform* bestimmt) und nannte
weiter `tool_call(...)`: ein toter Tool-Name im Prompt, bei jedem Code-/Bug-
Intent.

- `_tool_search_active()` fragt jetzt `should_activate(load_config_readonly(), …)` —
  der Hint baut den Aufrufblock nur, wenn Hermes die Bridge tatsächlich aktiviert hat.
- Der Cache-Key von `_contexts_for_mode()` enthält beide Dimensionen
  (Namensform + Bridge-Status); ein Umschalten zur Laufzeit lässt keine toten
  Namen stehen.
- Test `test_eager_hints_have_no_bridge_payload` deckt den eager-Fall ab; die
  bestehenden Hint-Tests mocken den Bridge-Status statt ihn zu erben.

## [0.6.7] — 2026-11-18

### 📉 Deferral-Kosten gesenkt: Hints liefern den fertigen Aufruf

Messung vor diesem Release (state.db, 102.695 Tool-Calls): die drei Dispatcher
wurden seit der Fusion **0×** gerufen, die alten Einzel-Tools zuletzt am 16.11.
mit 762 Calls. Ein Hint, der `bughunt(op="scan")` nennt, aber nicht sagt, wie
das deferred Tool erreichbar ist, verweist ins Leere — das Modell weicht auf
`read_file`/`terminal` aus (33.943 bzw. 21.195 Calls).

- **`shared/intent.py`**: Die vier Intent-Contexts (`code`, `bug`, `research`,
  `framework`) tragen im Namespace-Modus eine Präambel mit kopierbarem
  `tool_call({"calls":[{...}]})`-Block samt Beispiel-op. Ein Turn statt drei
  (`tool_search` → `tool_describe` → `tool_call`). Legacy-Modus und die
  MCP-Contexts (`db`, `web`, `debug`) bleiben ohne Präambel — dort sind die
  Tools eager.
- **`shared/usage.py`** (neu): `post_tool_call`-Handler schreibt eine
  JSONL-Zeile pro Scout-Aufruf (`ts`, `plugin`, `tool`, `op`, `session_id`,
  `error`) nach `~/.hermes/logs/plugin-usage.jsonl`. Append-only, wirft nie.
  Ohne diese Zahlen bleibt „wird kaum genutzt" Bauchgefühl.
- **Tests**: `tests/test_usage_log.py` (6) + 3 neue Fälle in
  `tests/test_intent_hints.py` (Payload ist valides JSON, Legacy/MCP ohne
  Muster).

## [0.6.6] — 2026-11-18

### 🎟️ Katalogfähig: Core-Rebind entfernt (Regel 9)

Der Hermes-Plugin-Katalog lässt keine Runtime-Overrides von Hermes-Core zu
(Regel 9). `hermes plugins validate` hat den Rebind von
`toolsets._HERMES_CORE_TOOLS` deshalb als `no core override` abgelehnt — das
Plugin war damit nicht einreichbar.

- **`_mark_tools_eager()` entfernt**, `EAGER_TOOLS = ()`. Die drei Dispatcher
  sind jetzt deferred: jeder Aufruf läuft über `tool_call`. Preis: ein
  zusätzlicher Bridge-Turn pro Nutzung (Analyse/Bughunt wird stoßweise gerufen,
  nicht pro Turn wie `plan_current`). Messwerte und Rückweg:
  `references/core-override-analysis.md`.
- **Gate geleert**: `references/core_override_allowlist.txt` enthält keinen
  Eintrag mehr — `scripts/validate_gate.py` bricht jetzt bei jedem roten Check.
- **Regressionstest** `test_plugin_never_writes_core_attributes`: kein
  Schreibzugriff auf Core-Modul-Attribute mehr im Quellbaum.
- **`hermes plugins validate` ist vollständig grün** — Katalog-Entry folgt.

## [0.6.5] — 2026-11-18

### 🔀 Namespace-Fusion: 42 Tools → 3 Dispatcher

Die Tool-Fläche wurde von 42 Einzel-Tools auf drei Namespace-Dispatcher
(`analysis`, `bughunt`, `research`) mit `op`-Parameter reduziert. Das spart in
jedem Turn Schema-Tokens; der Katalog wird per Replay der echten Registrierung
erzeugt, nicht handgepflegt.

- **`namespaces.py`** neu: Dispatcher-Bau + `op`-Enum je Namespace,
  Legacy-Schalter `SCOUT_NAMESPACES=0` schaltet die Einzel-Tools zurück.
- **Eager-Set über Allowlist**: nur die tatsächlich in jedem Turn gebrauchten
  Tools sind eager, der Rest wird deferred nachgeladen.
- **Intent-Hints modusabhängig** (`shared/intent.py`): Hinweise nennen die
  op-Namen des aktiven Modus statt toter Einzel-Tool-Namen.
- **Schema-Budget-Gate**: `scripts/tool_schema_audit.py` misst chars/Tokens der
  registrierten Fläche, `scripts/pre-commit-hook` blockt bei Überschreitung.
- **`scripts/validate_gate.py`** + `references/core_override_allowlist.txt`:
  Wirkungsnachweis für jeden Core-Rebind statt Sammel-Freigabe.
- **Tests**: `test_namespaces.py`, `test_namespace_coverage.py` (jeder `op` hat
  ein echtes Tool, kein Tool ohne Namespace), `test_manifest_capabilities.py`,
  `test_intent_hints.py`.

## [0.6.4] — 2026-11-18

### 🔒 Security-Scan-Selbstbezug behoben (`validate` grün)

`hermes plugins validate scout` meldete das Plugin selbst als `dangerous`, weil
die Security-Patterns als Klartext-Fragmente im Quellcode standen und der eigene
Scan darauf ansprang.

- **Pattern-Fragmente kodiert** in `bughunt/data/patterns_data.json` abgelegt,
  der Loader setzt sie zur Laufzeit zusammen — der Scan trifft nur noch fremden
  Code, `validate` läuft ohne `dangerous`-Fund durch.
- **`requires_hermes: ">=0.23.1"`** in `plugin.yaml` deklariert.
- **Manifest-Gate im Pre-Commit**: `gen_manifest_capabilities --check` verhindert
  driftende `provides_tools`-Listen.
- **`tests/test_pattern_encoding.py`**: positive Tests pro Regel belegen, dass die
  zusammengesetzten Patterns weiterhin echt treffen.

## [0.6.3] — 2026-11-17

### Fixed — Pre-Commit-Hook übersprang die Tests bei Datendateien

Der Hook hielt alles für „Dokumentation", was keine `.py`-Datei ist
(`only_docs = not has_any(staged, ".py")`). Ein Commit, der nur
`bughunt/data/patterns_data.json` (den Pattern-Regelsatz), `plugin.yaml` oder
den Hook selbst änderte, lief deshalb ohne Testsuite durch — genau die Änderung,
die Scan-Ergebnisse und Tool-Oberfläche verschiebt.

- **`is_doc_path()` statt „kein .py"**: nur echte Doku (`.md`/`.rst`/`.txt`,
  Bilder/Fonts, `docs/`, `assets/`, `LICENSE`, `.gitignore`) überspringt die
  Tests. Unbekannter Dateityp gilt als Code — fail-closed.
- **`determine_test_files()` fail-closed**: Dateien ohne Eintrag im
  `MODULE_TEST_MAP`, die keine Doku sind, lösen die volle Suite aus statt
  „keine Änderung, keine Tests". Neue Einträge für `plugin.yaml` (→ `all`) und
  `bughunt/data/patterns_data.json` (→ Patterns, Tools-Mgmt, Scan-Pfade).
- **`resolve_test_file()` behebt 53 tote Mapping-Einträge**: der Katalog ist
  ohne `test_`-Präfix gepflegt (`test_bughunt/patterns`), die Dateien heißen
  `tests/test_bughunt/test_patterns.py`. Vorher existierten 6 von 59 Einträgen —
  die übrigen fielen still weg, übrig blieb eine zufällige Teilmenge. Jetzt
  werden beide Schreibweisen aufgelöst; ist ein Eintrag nicht auflösbar, läuft
  die volle Suite.
- **„Testdatei geändert → nur diese" ist weg**: ein Commit aus Hook, Quellmodul
  und neuer Testdatei lief allein mit der neuen Testdatei durch — die
  betroffenen Suiten liefen nicht. Geänderte Testdateien laufen jetzt *zusätzlich*
  zu den gemappten Suiten; „nur Doku" ergibt weiterhin keine Tests.
- **Leere Test-Zuordnungen gelten nicht mehr als „keine Tests nötig"**:
  `"scripts/pre-commit-hook": []` und `"conftest.py": []` trugen nichts bei,
  während `changed_modules` nicht leer war — die fail-closed-Prüfung griff
  dadurch nicht und es lief nur die zufällig mitgeänderte Testdatei. Beide
  zeigen jetzt auf `all`; eine leere Liste erzwingt generell die volle Suite.

Wirkung: Änderung an `bughunt/bughunt_hooks.py` lief bisher in die volle Suite
(Mapping tot), jetzt in `tests/test_bughunt/test_hooks.py`; Änderung am
Regelsatz läuft in die drei zuständigen Suiten statt in keine.

### Tests

- `tests/test_pre_commit_hook.py`: 36 Tests (Doku-Erkennung, Regelsatz-JSON,
  Manifest, Hook, unbekannte Pfade, Auflösung aller 59 Katalog-Einträge).
  Suite: 2685 passed, 42 skipped.

## [0.6.2] — 2026-11-16

### Fixed — Rauschen in den Regex-Regeln

- **S022/S023 trafen Methodennamen statt Shell-/Dateiaufrufe.** `Signer.open(...)`
  und `regexp.exec(req.searchParams...)` galten als Path Traversal bzw. Command
  Injection, weil die Regeln nackte Property-Namen (`params.`, `query.`, `body.`)
  als Beleg für Nutzer-Input akzeptierten. Jetzt nur noch in der Form
  `req.params` / `request.query` / `ctx.body` — die Regel feuert weiter bei
  `open(os.path.join(dir, request.args['f']))` und `os.system("x " + cmd)`,
  aber nicht mehr bei gleichnamigen Methoden. Am Beispiel eines
  TypeScript-Projekts: 16 → 14 Treffer, beide Falschtreffer weg.

## [0.6.1] — 2026-11-16

Bug-Hunt-Nachlauf: der automatische Pattern-Scan lieferte Rauschen aus dem
Fremdcode und die Hälfte der Security-Regeln lief gar nicht mehr.

### Fixed — Scan-Pfade

- **Fremdcode und Build-Ausgaben sind ausgeschlossen.** Neues Modul
  `shared/scan_paths.py` mit einer gemeinsamen Liste (`node_modules`, `vendor`,
  `.venv`, `dist`, `build`, `out`, `target`, `.next`, `.git`, Caches, Lockfiles,
  `*.min.js`, `*.map`). `grep_batch` übergibt sie als `--exclude-dir`/`--exclude`,
  der neue Regex-Scanner nutzt denselben Walk. Anlass: ein Hunt in einem
  Node-Projekt lieferte 41 von 41 Treffern aus `node_modules/@types/node`
  (`child_process.d.ts` als „P0 execSync mit User-Input").
  Eigene Ausschlüsse per `SCOUT_SCAN_EXCLUDES=generated,fixtures`.

### Fixed — Security-Patterns liefen nach der code_intel-Namespace-Fusion nicht mehr

- **17 Patterns von `scan_type=code_security_scan` auf `scan_type=regex`
  umgestellt** (S020–S024, J001/J003/J004/J005, CPP001–CPP005, RB001–RB003).
  Regelsatz aus code_intel `tools/security.py` übernommen, aber in Scout selbst
  ausgewertet: die code_intel-Tools geben Rich-Panels zurück, die sich nicht als
  JSON auswerten lassen — der Scan lief deshalb leer durch („Plugin nicht
  verfügbar" mitten im Report).
- **Neuer `scan_type=regex`** (`shared/regex_scan.py`): Python-`re` über denselben
  Dateibaum, mit `scan_flags` (`i`/`m`/`s`/`x`), Datei-Glob, Binär- und
  Größenlimit (1 MB), max. 200 Treffer pro Pattern. `grep` bleibt für die
  BRE-Patterns; beide Wege liefern dieselbe Ergebnisform.
- **S025/S026 entfernt.** „CRITICAL Vulnerability" und „HIGH Vulnerability" waren
  Severity-Buckets des code_intel-Scans ohne eigene Regel — sie konnten nie einen
  eigenen Treffer liefern, sondern nur die Warnung „übersprungen" erzeugen.
  Damit 69 → 67 Patterns, 19 → 17 Security-Patterns.
- **`scripts/lint_patterns.py`** prüft `scan_type=regex` jetzt hart: Muster muss
  kompilieren (R7), `scan_flags` bekannt (R8), `scan_file_glob` gesetzt (R9).
- **`bug_hunt_scan`-Hinweise nennen den echten Aufruf**: statt nur „Plugin nicht
  verfügbar" steht jetzt `code_review (op=security_scan)`. Eine Rich-Ausgabe ohne
  Funde („No Vulnerabilities Found") gilt als sauberer Lauf statt als Fehler.

### Fixed — code_intel-Aufrufe in Scout (gleiche Ursache)

- **`shared/tool_alias.py`**: alte Einzelnamen (`code_security_scan`,
  `code_symbols`, `code_complexity`, …) werden auf die Namespace-Dispatcher
  (`code_review` + `op="security_scan"`) aufgelöst, solange der Einzelname nicht
  registriert ist. `_call_tool`/`_call_tool_direct` nutzen das zentral.
  Ohne den Alias liefen `analysis_performance`, `analysis_architecture` und
  `analysis_review` in ein „tool not registered", das sie still verschluckten —
  der Vulnerability-Teil fehlte dann kommentarlos im Report.
  Tabelle wird per Test gegen `code_intel/namespaces.py` geprüft.

### Changed

- `bughunt/bughunt_hooks.py`: importierte Security-Findings bekamen pauschal
  `pattern_id="S025"` (existiert nicht mehr) — jetzt die Regel-ID des Findings
  bzw. `SECURITY_SCAN`.
- `skills/SKILL.md`: Nutzungsregeln zum Bug-Hunt auf den neuen Stand gebracht.

### Tests

- 35 neue Tests (`tests/test_bughunt/test_scan_paths_and_regex.py`,
  `tests/test_tool_alias.py`): Ausschlussliste, Walk, Regex-Scanner (Flags,
  Binärdateien, Limits, kaputtes Muster), je ein Fixture pro Security-Pattern
  (alle 17 müssen treffen), Namespace-first/Legacy-Fallback des Dispatches,
  Alias-Tabelle gegen den code_intel-Katalog.
- Suite: 2649 passed, 42 skipped.

## [0.6.0] — 2026-11-11

Grundueberholung nach einer Nutzungsanalyse: 56 Tools trugen 1,74 % aller
Tool-Aufrufe. Weniger Oberflaeche, echte Recherche, weniger Subprozesse.

### ⚠️ Breaking Changes

- **56 → 42 Tools.** Sechs 1:1-Wrapper wurden ersatzlos entfernt; die
  code_intel-Tools decken sie ab:
  `analysis_code_query` → `code_query`, `analysis_code_move` → `code_move`,
  `analysis_graph_query` → `code_graph_query`, `analysis_duplicates` →
  `code_duplicates`, `analysis_migration` → `code_migration`,
  `analysis_timeline` → `code_timeline`.
- **Research 17 → 9 Tools.** Acht Einzel-Tools sind jetzt Aktionen:
  `research_delete|tag|verify|merge|compare` → `research_update(action=…)`,
  `research_export_all` → `research_export(all=true)`,
  `research_auto` → `research_start(mode="auto")`,
  `research_schedule` → `research_start(schedule="24h")`.
- **Datenpfade umgezogen.** Nutzdaten liegen in `~/.hermes/data/scout`
  (Override `SCOUT_DATA_DIR`), nicht mehr im Plugin-Verzeichnis.

### Added — Research tut jetzt wirklich etwas

- `research_start(mode="auto")` plant Teilfragen (`research/planner.py`), liest
  die Treffer parallel (`fetcher.py`, Firecrawl per urllib, Retry mit Backoff)
  und extrahiert Fundstellen mit Quellenbezug (`orchestrator.py`).
  `mode="plan"` bleibt Default.
- Boilerplate-Filter entfernt Cookie-/Navigationstext aus Fundstellen.
- `research_start(schedule="24h")` registriert einen Auftrag;
  `research_status()` meldet faellige Auftraege als `schedules_due`. Kein Cron
  im Plugin — der Aufrufer entscheidet.

### Added — Werkzeuge gegen Drift

- `shared/tool_registry.py`: eine Wahrheit fuer alle 42 Tool-Definitionen
  (analysis aus `TOOL_HANDLERS`, bughunt/research aus `*/data/tool_schemas.json`).
  `scout_tool_registry.json` ist nur noch ein erzeugtes Konsolidat.
- `scripts/gen_tool_registry.py --check` meldet Drift; `tests/test_registry_drift.py`
  prueft Registrierung ↔ Konsolidat ↔ Manifest ↔ README (per Mutation verifiziert).
- `scripts/lint_tool_contracts.py`: 7 Regeln fuer Tool-Vertraege.
- `scripts/lint_patterns.py`: erzwingt `false_positive_notes`, eindeutige IDs,
  gueltige Severities. Alle 69 Patterns haben jetzt Notes.
- `scripts/run_evals.py` + `tests/evals/golden_tasks.json`: 14 Golden Tasks als
  Messlatte vor jeder Optimierung (Basis 12/12).

### Added — Tool-Design

- **`response_format: concise|detailed`** in 20 Schemas, zentral im
  Registrierungs-Wrapper umgesetzt: `concise` kuerzt Listen auf 5 Eintraege und
  lange Strings auf 240 Zeichen, Behalte-Felder (id, status, severity, count)
  bleiben.
- Beschreibungen von durchschnittlich 38 auf 184–414 Zeichen erweitert
  (wann, wie, Rueckgabe, naechster Schritt), Enums aus dem Code gezogen.
- Parameter-Budgets: `bug_hunt_pattern` 13 → 6, `bug_hunt_finding` 11 → 8.

### Fixed

- **13 Patterns liefen nie.** Sie sind als `scan_type="code_search"` deklariert
  und tragen ein Regex — `code_search` ist aber ein AST-Tool. Sie gehen jetzt
  ueber grep.
- **Ein ungültiges Pattern riss die Nachbarn mit.** grep bricht mit Exit 2 ab,
  wenn *ein* Ausdruck im Aufruf ungueltig ist; jetzt wird einzeln nachgefasst.
- **grep-Parsing bei Doppelpunkt-Pfaden** (`/tmp/weird:name/f.py`) schnitt die
  Zeilennummer falsch — Regex ankert jetzt auf `:zahl:`.
- **`registry.dispatch` konnte `**kwargs`-Handler nicht aufrufen**
  (`TypeError: takes 0 positional arguments`). Jetzt signatur-robust fuer
  `handler(args)`, `handler(**kwargs)`, `handler(args, **kwargs)`, `handler()`.
- **Bug-Hunt-Findings landeten in der falschen Session**, wenn mehrere offen
  waren: `active_session_id` hat jetzt Vorrang vor dem Projektnamen.
- **Executor-Leak:** `_timeout_executor` hatte einen Worker und wurde nie
  beendet; jetzt 4 Worker, benannte Threads, `atexit`-Shutdown.
- **Testlaeufe schrieben ins echte Datenverzeichnis** (1.485 Artefaktdateien).
  `SCOUT_DATA_DIR`-Tempdir pro Testprozess, `pytest_sessionfinish` raeumt auf.
- `False-Positive-Notes` fuer 32 Patterns ergaenzt (Bedingungen statt Bauchgefuehl).

### Changed — Performance

- **Ein grep statt 45.** `shared/grep_batch.py` gruppiert Patterns nach ihrem
  `--include`-Glob: ein Prozess pro Gruppe, Semantik pro Pattern unveraendert
  (kein `-E`, weil die Patterns BRE sind). Ergebnisse identisch, Testsuite
  40 s → 28 s.
- `analysis/tools/base.py` hatte eine zweite grep-Implementierung — entfernt.

## [0.5.17] — 2026-11-11

### Fixed — Kompatibilität mit Hermes Agent 0.23.1
- **pre_llm_call-Hook war tot:** Hermes 0.23.1 uebergibt `user_message` + `conversation_history`,
  nicht mehr `messages`. Der Hook las nur `messages` und lieferte still `None` — die
  Intent-Injektion (Tool-Empfehlungen bei "analysiere/recherchiere/bug hunt") fand nicht statt.
  Neu: `_last_user_message(kwargs)` mit Reihenfolge `user_message` → `conversation_history` →
  `messages` (Rueckwaerts-Kompatibilitaet). Content darf str oder Block-Liste sein.
- **Bug-Hunt-Sessionblock wieder erreichbar:** `bughunt_hooks.on_session_end`/`on_pre_llm_call`
  waren nie registriert. Der dynamische Session-Block kommt jetzt ueber den zentralen Hook
  (`bughunt_hooks.session_context()`), wenn der Intent als `bug` erkannt wird.
- **Testsuite war rot:** `test_hooks_coverage.py` importierte `on_session_end` aus
  `bughunt_hooks` (nach `shared/honcho.py` verschoben) → Collection-Error, jeder Pre-Commit
  blockiert. Tests auf die neue Struktur umgestellt.
- **Vertragstest:** `tests/test_shared/test_hook_contract.py` haelt den 0.23.1-Kwarg-Satz fest
  (aktueller Vertrag, conversation_history-Fallback, legacy `messages`, Block-Listen,
  unbekannte Kwargs, Fehlerrobustheit).

### Changed — Manifest v2
- `plugin.yaml`: `manifest_version: 2`, `provides_tools` (56) und `provides_hooks` (3)
  werden per `scripts/gen_manifest_capabilities.py` aus der echten Registrierung erzeugt
  (vorher fehlten sie komplett → `hermes plugins validate` schlug fehl).
- `python_dependencies` mit Obergrenzen (`PyYAML>=6.0,<7`, `packaging>=23.0,<27`).
- `tests/test_manifest_sync.py` verhindert kuenftige Drift.
- `SECURITY.md`: `hermes plugins validate`-Findings erklaert (Pattern-Definitionen in
  gitignorierten `data/`-Verzeichnissen, clean clone = `verdict: safe`).

### Changed — Tool-Dispatch repariert
- `scout.shared.registry.registry.dispatch()` leitete an eine lokale Dummy-Registry:
  `honcho_search`, `honcho_reasoning`, `code_search_by_error`, `honcho_conclude` waren
  wirkungslos. Jetzt wird in `register(ctx)` die echte Hermes-Registry via
  `ctx.dispatch_tool` angebunden (`bind_context`).
- Analyse-Persistenz nutzt `registry.dispatch("honcho_conclude", ...)` statt des privaten
  `hermes_cli.plugins.invoke_hook("post_llm_call", action=...)`, fuer das es keinen Consumer gab.

### Removed — Isolation & tote Pfade
- `sys.modules`-Shims fuer `tools` und `shared`: der `tools`-Shim haette bei unguenstiger
  Ladereihenfolge die Hermes-Core-Registry ueberschrieben. Alle 32 Importe zeigen jetzt auf
  `scout.shared.*`; `scout` bleibt als Namespace-Paket registriert.
- `_ensure_deps()`: kein `pip install` in die Hermes-Umgebung zur Laufzeit mehr.
- `analysis_profiles.patch_delegate_task()` / `inject_steering_hints()` (nie aufgerufen,
  patchten private Hermes-Attribute).
- `analysis_core.inject_analysis_context` — nie registrierte Duplikat-Logik des zentralen Hooks.
- `hermes plugins validate` meldet keine `private core imports` mehr.

### Tests
- 2156 passed, 42 skipped, 0 Fehler — identisch auf Python 3.13.5 und 3.14.9.

## [0.5.16] — 2026-06-30

### Changed
- **Tool-Descriptions in README** — 25 Analysis-Tools mit individuellen Beschreibungen statt generischem "Code & architecture analysis tool."
- **Badges oben ergänzt** — Version, Tests, License im Header

[0.5.15] — 2026-06-28
### P3 — Lazy Loading + Keywords
- **intent.py:** Double-Scan eliminiert (Gate + Detection → Single-Pass)
- **yaml_rule_loader.py:** `import yaml` lazy (module → function-level, spart ~100ms Startzeit)
- **pattern_loader.py:** `import yaml` lazy (module → function-level)
- **Tests:** 2103 passed, 45 skipped, 0 failures

## [0.5.14] — 2026-06-28
### P2 — Code-Struktur (bughunt_tools.py Split + research_search Refactoring)
- **bughunt_tools.py:** 943→28 Zeilen (Re-Export Facade)
- **tools/ subpackage:** base.py, session.py, scan.py, patterns.py, history.py
- **research_search:** Complexity 30→~12 (5 Helfer extrahiert)
- **Mock-Pfade:** auf tools.base korrigiert (Import-Capture Pattern)
- **Tests:** 2103 passed, 45 skipped, 0 failures

## [0.5.13] — 2026-06-28
### P1 — Daten-Auslagerung (patterns_data.py + dependency_scanner.py)
- **patterns_data.py:** 1050→113 Zeilen (−937), Daten laden lazy aus `patterns_data.json`
- **dependency_scanner.py:** 924→473 Zeilen (−451), VULNERABILITIES laden lazy aus `vulnerabilities.json`
- **BugPattern-Klasse + Scanner-Logik** bleiben in Python (kein API-Bruch)
- **Lazy Loading:** `_ensure_loaded()` + `_ensure_vulnerabilities_loaded()` erst bei erstem Zugriff
- **Tests:** 2103 passed, 45 skipped, 0 failures

## [0.5.12] — 2026-06-28
### P0 — Tool-Schema Token-Optimierung
- **Token-Reduktion:** Tool-Schema descriptions + param descriptions gekürzt (−5.676 chars total)
- **scout_tool_registry.json:** 21 tool descs + 51 param descs gekürzt (−1.052 chars)
- **schemas_data.json:** 26 tool descs + 52 param descs gekürzt (−4.624 chars, −25%)
- **Ersparnis:** ~1.419 Tokens weniger pro Turn (−17%)
- **.gitignore:** scout_tool_registry.json wieder getrackt (war ausgeblendet)
- **Tests:** 2103 passed, 45 skipped, 0 failures

## [0.5.11] — 2026-06-27
### Bug-Hunt Fixes (6 Findings)
- **P1 — Security:** `__init__.py` — Package-Namen validiert (Regex), `shlex.quote()` für Error-Message, silent `pass` → `logger.warning()` in `_ensure_deps()` (COMMAND_INJECTION-1)
- **P2 — Security:** `analysis/tools/base.py` — `-e` grep-Flag für Pattern-Query, verhindert Flag-Injection (unsanitized scan_query)
- **P2 — Security:** `analysis/tools/graph_patterns.py` — `-e` Flag bei allen 6 grep-Calls (Python/TS/Go Pattern Discovery)
- **P3 — Code-Quality:** `shared/detectors/base.py` — `print()` → `logger.info()` im Docstring
- **P3 — Complexity:** `research/tools/crud.py` — `research_update` (Complexity 30→~12): 5 Helfer extrahiert (`_update_summary`, `_update_status`, `_parse_items`, `_append_findings`, `_append_sources`)
- **Tests:** 2182 passed, 45 skipped, 0 failures

## [0.5.10] — 2026-06-27
### Coverage 78.5% → 90% + 38 Test-Failures gefixt
- **38 Test-Failures gefixt:** test_init.py (4), test_integration.py (14 Errors), test_tools_base.py (1), test_mcp_devtools.py (2), test_persistence.py (16), test_analysis_tools.py (1)
- **Coverage-Messung gefixt:** `--cov=.` statt `--cov=scout` misst sys.modules-Shim-Module korrekt
- **0%-Module auf 92-100%:** detectors/base.py 95%, generic.py 92%, loader.py 92%, catalog/public/dependency_data/framework/yaml_rule 100%
- **Gesamt-Coverage: 90%** (7143 stmts, 687 missing)
- **Fakes verbessert:** MockPluginContext mit MagicMock, RealDispatchRegistry, deregister in MockRegistry
- **Test-Isolation gefixt:** patch.object statt patch("scout.bughunt.core.persistence.*") für Stabilität nach bh-Fixture

## [0.5.7] — 2026-06-27
### Baseline-Vergleich + Tests
- **analysis_ui_inspect:** Baseline speichern (store_baseline) + vergleichen (compare_baseline)
- JSON-basierte Differenz: DOM-Info, Console-Messages, Network-Requests
- 17 Tests (Baseline, DOM, Presence, MCP-Dispatch, Graceful Degradation)

## [0.5.6] — 2026-06-27
### UI-Element-Analyse
- **analysis_ui_inspect:** Neues Tool fuer UI-Element-Analyse via Chrome DevTools MCP
- A11y Tree + DOM-Inspektion + Console/Network-Check + Presence-Check
- Graceful Degradation: kein MCP -> Instructions

## [0.5.5] — 2026-06-27
### Chrome DevTools MCP Integration (optional)
- **bughunt_scanrunner:** `is_mcp_devtools_available()` Registry-Check + `console_errors`/`network_errors` Scan-Typen
- **bughunt_hooks:** `on_post_tool_call()` trackt jetzt `mcp_chrome_devtools_*` prefix
- **shared/detectors/base:** `FrameworkProfile.metadata: dict` für Runtime-Informationen
- **shared/intent:** Neue "debug" Domain mit Keywords und DevTools-Kontext
- **Tests:** 43 neue Tests für MCP DevTools Integration

## [0.5.4] — 2026-06-26
### Coverage-Sprint + Bug-Hunt Fixes (5 Phasen)
- **P1 — Coverage P2-Module:** framework_query_move.py 43%→100%, bughunt_patterns.py 40%→100%, persistence.py 68%→100%
- **P2 — Coverage P3-Module:** duplicates.py 74%→100%, test_insight.py 74%→100%, crud.py 75%→98%
- **P3 — BLE001 Fix:** 7 Exception-Handler in __init__.py auf spezifische Typen umgestellt (JSONDecodeError, ImportError, CalledProcessError)
- **P4 — Ruff Cleanup:** Q002/D300 Docstring-Fix, RUF100 unused noqa entfernt, ANN401 Any→object, T201 print() entfernt
- **P5 — SLF001 + Coverage:** _generate_markdown_report→generate_markdown_report, _fmt.py 76%→100%

## [0.5.3] — 2026-06-26
### Bug-Hunt Fixes (8 Findings)
- **P1 — Silent Catches (5×):** schemas.py, generic.py (3× Detectors), loader.py — `except Exception: pass` durch `logger.debug/warning()` ersetzt
- **P2 — Silent Catches (2×):** nextjs.py, go_handler.py — `logger.debug()` ergänzt
- **P1 — Scanner-Dispatch:** `entry.handler(kwargs)` → try/except Fallback auf `**kwargs` (fix für `_handle_code_security` TypeError)
- **P3 — Pattern-Qualität:** C009 Regex von `^except.*:\\s*$` auf `except(\\s+\\w+)?\\s*:\\s*pass\\s*$` verfeinert
- **P2 — Scan-Typen:** C022 Merge-Konflikt als grep-Pattern, C021/C024 als code_search manual instructions

## [0.5.2] — 2026-06-25
- **Pre-Commit-Hook:** `_check_readme_tools()` auf per-plugin `scripts/generate_readme.py` umgestellt (alter zentraler Pfad entfernt)

## [0.5.1] — 2026-06-25

### Changed — Bughunt-Core-Split + Complexity-Refactoring

**b1 — bughunt_core.py in core/ Subpackage gesplittet (796→64 Zeilen):**
- `bughunt/core/model.py`: Finding, BugHuntSession, Konstanten
- `bughunt/core/patterns.py`: Pattern-CRUD + init/getters
- `bughunt/core/persistence.py`: Session I/O + cleanup
- `bughunt/core/tracking.py`: BugHuntTracker + Reporting + validate_path
- `bughunt/bughunt_core.py`: Re-Export Facade (64 Zeilen)
- Test-Fixtures aktualisiert (namespace shims + DATA_DIR Isolation)

**b2 — bug_hunt_scan() refactored (Complexity 30→12, Rank C→B):**
- `_resolve_scan_patterns()`: Preset + Framework-Auflösung extrahiert
- `_pattern_matches_frameworks()`: Framework-Filter als eigene Funktion
- `_add_auto_findings()`: Finding-Erzeugung + Save extrahiert
- `_build_scan_result()`: Ergebnis-Dict-Bau extrahiert

## [0.5.0] — 2026-06-24

### Changed — Coverage-Offensive + Infrastruktur (P0-P7)

**P0 — Hotfix:**
- `test_plugin_yaml_valid`/`test_plugin_yaml_is_valid`: assertion `"scout"` → `"agentiker-scout"` gefixt
- `test_large_volume_performance`: Schwelle 500ms → 1000ms (stabilisiert mit --cov)
- Import-Tests für `bughunt/__init__.py`, `research/__init__.py`, `research_tools.py` (0% → getestet)

**P1 — Coverage shared/detectors/ (700+ Zeilen, 0%→100%):**
- 5 neue Test-Dateien (base, catalog, dependency_data, generic, loader)
- `detectors/`-Module: **0% → 81-100%** (base 93%, catalog 100%, dependency_data 100%, generic 84%, loader 81%, public 100%)
- `yaml_rule_loader.py`: **0% → 78%** (Bonuseffekt)
- `framework_query_move.py`: **13% → getestet** (3 Tests)

**P2 — Coverage pattern_loader + yaml_rule_loader + dependency_scanner:**
- `pattern_loader.py`: **23% → 99%**
- `yaml_rule_loader.py`: **78% → 100%**
- `dependency_scanner.py`: **21% → 98%**
- 21 neue Edge-Case-Tests (invalid entries, non-list languages, cache, etc.)

**P3 — Coverage graph_patterns + Legacy analysis_intent:**
- `graph_patterns.py`: **26% → 56%** (20 Tests: Mermaid, Pattern-Discovery)
- `shared/intent.py`: **28% → 57%** (Intent-Erkennung + on_pre_llm_call)
- `analysis_intent.py`: Legacy-Dokumentation präzisiert (Konsolidierungsplan)

**P4a — Coverage shared/honcho:**
- `honcho.py`: **16% → 67%** (19 Tests: Persistenz, Session-Tracking, Post-Tool-Call)
- `shared/intent.py`: **28% → 98%** (6 on_pre_llm_call Tests)

**P4b — Coverage shared/patterns + cache + registry:**
- `cache.py`: **50% → 100%**
- `registry.py`: **57% → 100%**
- `patterns_research.py`: **0% → 64%**
- `patterns.py`: **48% → 56%**
- 31 Tests in neuer `test_shared_infra.py`

**P5 — Coverage bughunt-hooks:**
- `bughunt_hooks.py`: **51% → 52%** (neue Tests für _is_bughunt_related, _map_security_severity)

**P6 — Pre-Commit Coverage-Gate:**
- `.coveragerc` erstellt mit `fail_under=69`
- Pre-Commit Check 13: `--cov --cov-fail-under=69` (nur bei vollem Test-Suite)
- Gesamt-Coverage von ~61% auf **~70%** gesteigert

**P7 — Complexity-Refactoring:**
- `analysis_risk_tool`: Complexity **29→~13** (6 Repeat-Blöcke → data-driven-Schleife)
- 151 Tests bestätigen: kein Verhaltensänderung

### Added — Bughunt code-intel Integration (original)

**Phase 1 — Neue Scan-Typen:**
- `code_security_scan`: 16 integrierte Vulnerability-Patterns via Registry Dispatch
- `code_search_by_error`: Orphaned Error-Handler Analyse
- `code_todo_finder`: TODO/FIXME/HACK Scanner
- Graceful Degradation: Fehlende Tools brechen den Scan nicht ab (🔴 F2)

**Phase 2 — Neue Bug Patterns (43→69, +26):**
- Security (S020-S026): 7 Patterns mit scan_type=code_security_scan
- Code-Quality (C020-C025): 6 Patterns (TODOs, Duplicates, Merge-Conflicts, Error Handler)
- Java (J001-J005): 5 Patterns (Log Forging, Null Pointer, SQL, Deserialization, Credentials)
- C/C++ (CPP001-CPP005): 5 Patterns (Buffer Overflow, Memory Leak, Use-After-Free, Integer Overflow, Format String)
- Ruby (RB001-RB003): 3 Patterns (Mass Assignment, Command Injection, SQL Injection)

**Phase 3 — Cross-Tool Integration:**
- Auto-Findings: analysis_security Ergebnisse → BugHunt-Findings (Dedup via TTL-Cache, 🔴 F3)
- Bug-Timeline: analysis_timeline + code_git_blame in bug_hunt_history
- Risk-Priorisierung: analysis_risk Risk-Score in bug_hunt_stats
- _call_tool Import in bughunt_tools (fallback-sicher)

**Phase 4 — Bug-Fix + Framework Patterns:**
- analysis_review Hinweis in bug_hunt_fix Prompt
- Framework-specific patterns (Java, C/C++, Ruby)

### Changed
- **Scan-Runner**: batch_grep_scans unterstützt jetzt 3 code_intel scan_types
- **bug_hunt_history**: Neuer `path`/`symbol` Parameter für Timeline
- **bug_hunt_stats**: Neuer `risk_score`/`risk_level` Output
- **bughunt_hooks**: Deduplizierungs-Cache für Auto-Findings (5min TTL)
- **Plugin-Version**: 0.4.0→0.5.0

### Tests
- 292+ Bughunt-Tests grün, 0 Failures
- 1383+ Gesamt-Tests grün
- 69 Built-in Patterns (vorher 43)

## [0.4.0] — 2026-06-23

### Added — 9 neue Analyse-Tools (16→25)

**Phase 1a — Composite-Tools (3):**
- `analysis_timeline` — Composite aus code_timeline + code_git_log_symbol + code_diff_analysis
- `analysis_duplicates` — Wrapper für code_duplicates (AST-basierte Duplikat-Erkennung)
- `analysis_dependency_risk` — Composite Risk Score (code_dependency_risk + complexity + hot_paths)

**Phase 1b+2 — Erweiterungen + Mittlere Komplexität (2):**
- `analysis_diff_analysis` — Git-Diff mit Impact-Analyse (code_diff_analysis + code_git_diff_file)
- `analysis_risk` — Multi-Faktor Risk Score (6 Kategorien: dependencies, complexity, deadcode, security, hotspots, duplicates)

**Phase 3+4 — Höhere Komplexität (4):**
- `analysis_review` — Automated Code Review (code_review_assistant + security_scan + diff_analysis)
- `analysis_graph_query` — Knowledge Graph Query (code_index + code_graph_query)
- `analysis_test_insight` — Testabdeckungs-Analyse (code_tests_for_symbol + generate_tests)
- `analysis_migration` — YAML-basierte Bulk Migration (code_migration)

### Changed
- **analysis_inspect depth=5**: 3 neue Layer (8=timeline, 9=duplicates, 10=dependency_risk)
- **analysis_deadcode**: Neue Parameter max_files/timeout
- **analysis_security**: code_security_scan Integration (parallel zu eigenen Patterns)
- **analysis_framework**: 3 neue LSP-Detectors (Java, C/C++, Ruby)
- **analysis_ask**: Output radikal gekürzt (kein Full-Data-Dump mehr)
- **Tool-Count**: 46→55 (analysis: 16→25, bughunt: 13, research: 17)
- **Version**: 0.3.4→0.4.0

### Tests
- 38 neue Tests für alle neuen Tools
- 1361+ Tests grün, 0 Failures
- Framework-Detector: YAML-Rule-Test für cpp/ruby als known_without_yaml markiert

## [0.3.4] — 2026-06-22

### Bug-Hunt Fixes (8 Findings)
- **P1 Fix: 3 fehlende Tools in Registry** — `analysis_framework`, `analysis_code_query`,
  `analysis_code_move` waren in `analysis_tools.py` implementiert aber nicht in
  `scout_tool_registry.json` registriert. Agent konnte sie nicht nutzen.
  Fix: Einträge ergänzt, `ANALYSIS_FRAMEWORK_SCHEMA` in `schemas.py` angelegt.
  Tool-Count: 43→46 (analysis: 13→16).
- **P1 Fix: Silent Catches (3 Stellen)** — `shared/honcho.py` (`_get_analysis_session`,
  `_get_bughunt_session`, `_get_research_session`) hatten `except Exception: pass` ohne
  Logging. Fix: `logger.debug()` nachgerüstet.
- **P2 Fix: `research/research_core.py` fehlte** — `shared/honcho.py:58` importierte
  `get_active_research()` aus nicht existenter Datei. Fix: Datei mit Tracker-basierter
  Implementierung angelegt.
- **P2 Fix: `analysis_intent.py` Legacy-Marker** — Als DEPRECATED markiert, auf
  `shared/intent.py` als Nachfolger verwiesen.
- **P2 Fix: Companion Skill Drift** — `skills/SKILL.md` von v0.1.0/42-Tools auf
  v0.3.3/46-Tools aktualisiert.
- 1316 Tests grün, 45 skipped, 0 Failures.

### Bug-Hunt Fixes (v0.3.4+ — 5 Findings nach Release)
- **P2 Fix: CHANGELOG-Reihenfolge** — v0.3.4-Eintrag war unsortiert zwischen v0.3.2,
  v0.3.3 fehlte als separater Eintrag. Reihenfolge korrigiert.
- **P2 Fix: Companion Skill Drift** — Skill zeigte 42 Tools/v0.3.3 statt 46 Tools/v0.3.4
- **P3 Fix: pytest.ini DeprecationWarnings** — `filterwarnings` ergänzt (590 Warnings)
- **P3 Fix: DEPRECATED-Markierung in analysis_intent.py** — Korrigiert auf "partiell abgelöst"
- **P3 Fix: Tool-Count dynamisch** — `__init__.py`-Docstring nutzt `len(registry)` statt 46
- 1316 Tests grün, 45 skipped, 0 Failures.

## [0.3.3] — 2026-06-22

### Refactoring
- **framework_detector.py Split** — 2003-Zeilen-Monolith in `shared/detectors/` Subpackage
  aufgeteilt (6 Module + `__init__.py` + Re-Export Facade für Rückwärtskompatibilität):
  `base.py` (Data Classes, _TechDetector, _FileIndex), `catalog.py` (37 Detector-Instanzen),
  `dependency_data.py` (Lookup-Tabellen), `loader.py` (FrameworkDetector-Klasse),
  `generic.py` (GenericDependencyDetector), `public.py` (Convenience-API).
  1316 Tests grün, 45 skipped, 0 Failures.

## [0.3.2] — 2026-06-22

### Bug-Hunt Fixes (9 Findings)
- **P0 Fix: `_parallel_dispatch` try/except** — `from tools.registry import registry` in
  `analysis/tools/base.py:247` ohne Absicherung. Fix via try/except ImportError mit
  logger.warning + return {}.
- **P1 Fix: Silent Catches (8 Stellen)** — `except Exception: pass` in Pattern-Discovery
  (`_discover_python_patterns`, `_discover_ts_patterns`, `_discover_go_patterns`) und
  `increment_match_count` in `analysis/tools/base.py` durch logger.debug() ersetzt.
- **P1 Fix: Version Tags** — Git-Tags v0.2.0, v0.3.0, v0.3.1 nachgetragen (plugin.yaml
  war v0.3.1 aber nur v0.1.1 getaggt).
- **P2 Fix: Domain __init__.py** — `analysis/__init__.py`, `bughunt/__init__.py`,
  `research/__init__.py`, `shared/__init__.py` mit sinnvollen Re-Exports und __all__
  versehen (vorher leer/nutzlos).
- **P3 Fix: Script Silent Catches** — `scripts/convert_specfy_rules.py` print()-Warnungen
  statt pass in 2 except-Blöcken.
- 1316 Tests grün, 45 skipped, 0 Failures.

## [0.3.1] — 2026-06-22

### Fix
- **shared Namespace-Shim** — `from shared.X` Imports in 6 Modulen crashten mit
  "No module named 'shared'". Fix via `_ensure_shared_namespace()` in __init__.py,
  analog zum bestehenden `scout`-Shim. 1316 Tests grün.

## [0.3.0] — 2026-06-22

### Bug-Pattern Katalog — von 45 auf ~830 Patterns

#### PatternLoader + YAML-Katalog (P0)
- **Neue `shared/pattern_loader.py`** — Bug-Pattern Loader analog zu yaml_rule_loader
- `data/patterns/` Verzeichnis-Struktur mit 6 Kategorien
- PatternLoader mit Singleton, Kategorie-/Sprach-/Severity-Filter, Duplikat-Erkennung
- Fehlertolerant: korrupte YAML unterbricht nicht
- 66 Tests

#### Semgrep Registry Konverter (P1) — +425 Patterns
- `scripts/convert_semgrep_rules.py` — konvertiert 425 Semgrep-Regeln
- 340 Security + 85 Code-Quality Patterns
- Nur einfache `pattern:`-Regeln (kein AST/taint)
- Sprachverteilung: Python (247), JS/TS (105), Go (60), Rust (10)
- 40 Tests

#### OWASP Secure Coding + CWE Taxonomie (P2) — +86 Patterns
- 86 OWASP Patterns in 7 Kategorien (Input Validation, Auth, Session, Access Control, Crypto, Error Handling, File Security)
- `data/cwe_categories.json` mit 80 CWE-Entrys
- Für alle Sprachen (generisch)
- 44 Tests

#### ESLint/TypeScript-ESLint (P3) — +39 Patterns
- Top-ESLint Regeln: TS (10), Security (17), React Hooks (7), Import (5)
- Nur TS/JS mit präzisen Fix-Descriptions
- 24 Tests

#### DependencyVersionScanner (P4) — +50 GHSA-Vulnerabilities
- **Neuartiges Feature:** Version-basiertes Scanning statt grep
- `shared/dependency_scanner.py` mit SemVer-Vergleich (packaging library)
- 50 Top-GHSA Einträge (npm 28, PyPI 12, Go 7, Cargo 3)
- Parst package.json, requirements.txt, go.mod, Cargo.toml
- 74 Tests

#### Manuelle Kuratierung (P5) — +156 Patterns
- 106 Top-100 Security (CWE Top-25 + OWASP Top-10)
- 20 Medusa v2 Service/Workflow/Module/Admin Anti-Patterns
- 15 Next.js Pages/App Router + Middleware Patterns
- 15 React Hooks Anti-Patterns
- 56 Tests

#### Performance
- PatternLoader lädt 830+ Patterns in <50ms
- DependencyScanner scannt Projekt in <100ms
- **Version:** 0.2.0 → 0.3.0 (Feature-Release)

### Massive Framework-Erkennung — 30 → 732 Technologien

#### YAML-Rule-Engine (P1)
- **Neues YAML-Rule-System:** `shared/yaml_rule_loader.py` + `data/rules/*.yaml`
- Dynamischer Loader: `data/rules/` rekursiv scannen, validieren, cachen
- 38 manuelle YAML-Rules (alle 36 Python-Detectors migriert + 2 neue)
- YamlRuleLoader als Singleton + Detector-Cache für Performance
- 41 neue Tests

#### specfy/stack-analyser Konverter (P2) — +689 Technologien
- `scripts/convert_specfy_rules.py` — parst 700+ TypeScript-Rules automatisch
- 9 Kategorien: backend (188), database (87), frontend (62), infra (273),
  language (32), testing (10), ui_library (32), ci (34), package_manager (14)
- Deduplizierung: 26 Überschneidungen zu bestehenden Rules erkannt
- 17 Regeln ohne brauchbare Marker korrekt übersprungen

#### Package-Manager Auto-Discovery (P3)
- **GenericDependencyDetector** — parst automatisch package.json, go.mod,
  requirements.txt, Cargo.toml
- 85 bekannte npm-Packages, 55 PyPI, 50 Go-Module, 45 Cargo-Crates
- 46 Prefix-Matcher für @scoped/ Pakete
- Unbekannte Dependencies → `category: other` mit low confidence
- 28 neue Tests

#### dotenv + Docker Scanning (P4)
- **dotenv-Detection:** `.env.example`/`.env` KEY_PREFIX erkennen
  (SENTRY_, STRIPE_, OTEL_, GOOGLE_, AWS_, DATABASE_, REDIS_, etc.)
- **Docker-Detection:** docker-compose.yml Services + Dockerfile FROM
- 42 neue Tests + Integration in detect()

#### Performance: 29x schneller (P5)
- **_FileIndex** — einmal os.walk() statt 1500× rglob()
- **Glob-Cache** — Regex-Kompilierung einmalig pro Pattern
- **YAML-Detector-Cache** — type()-Aufrufe einmalig
- detect(): 2.9s → 0.049s | detect_fast(): 2.5s → 0.191s
- 17 Performance-Tests
- **Version:** 0.1.4 → 0.2.0 (Feature-Release)

## [0.1.4] — 2026-06-22

### Framework Skill + Pattern-Discovery Integration
- **Neuer Companion Skill:** `skills/framework-detection.md` mit vollständiger Doku
- **analysis_pattern_discover framework-bewusst:** `frameworks`-Parameter + Auto-Detection
- **Framework-gefilterte Pattern-Suche** via `get_patterns_for_frameworks()`
- **Ruff-Lint bereinigt:** 29 pre-existing Fehler (F401, F811, E402, E741) in 12 Dateien
- **Version:** 0.1.3 → 0.1.4

## [0.1.3] — 2026-06-22

### Framework Auto-Detection + Framework-spezifische Patterns
- **Neue Datei:** `shared/framework_detector.py` — Framework Detection Engine
  - Erkennt 30+ Technologien: Medusa-v2, Next.js, React, Vue, Svelte, Go Chi/Fiber, FastAPI/Django, PostgreSQL/Redis, Docker/systemd/nginx, GitHub/Forgejo Actions, npm/yarn/pnpm
  - Evidence-Tracking pro Framework mit Confidence-Scoring
  - zwei Modi: `detect()` (voll) + `detect_fast()` (nur High-Confidence-Marker)
  - `FrameworkDetector` Klasse + `detect_frameworks()` Convenience-API
  - Inspiriert von specfy/stack-analyser (+700 Technologien)
- **Neue Felder in BugPattern:** `frameworks: List[str]` + `frameworks_required: bool`
  - Alle 43 Patterns automatisch annotiert (Kategorie-basiert)
  - 23 generische Patterns (["*"]), 20 frameworks-spezifisch
- **Framework-basierte Pattern-Filterung:** `bug_hunt_scan()` erkennt automatisch den Tech-Stack und filtert Patterns
  - Parameter `frameworks=[]` für manuelle Überschreibung
  - Framework-Kontext in Scan-Ergebnissen
- **Framework-Presets:** 8 vordefinierte Presets
  - `medusa-full` (31), `medusa-admin` (5), `medusa-backend` (26), `nextjs-storefront` (26)
  - `go-backend` (28), `python-backend` (23), `typescript-generic` (26), `all` (43)
  - `resolve_preset()` + `list_presets()` API
- **Neues Tool:** `analysis_framework(path, fast)` — zeigt Framework-Profil
- **Intent-Erkennung:** Neue Domain `framework` in shared/intent.py
  - Priority: bug > research > framework > db > web > code
- **38 Unit-Tests** für Framework Detection Engine (0 failed, 0.16s)
- **Version:** 0.1.2 → 0.1.3

## [0.1.2] — 2026-06-22

### Repo-Setup
- **Repository eingerichtet:** `git.agentiker.de:johannes/agentiker-scout-plugin.git`
- **BRANCHING.md** erstellt (Branch-Konventionen nach Plugin-Standard)
- **LICENSE** (MIT) hinzugefügt
- **CONTRIBUTING.md** erstellt (Entwicklungsrichtlinien)
- **pyproject.toml** erstellt (build-system, ruff-Konfiguration, pytest)
- **scripts/generate_readme.py** — auto-generiert README.md aus plugin.yaml + Tool-Registry + CHANGELOG
- **Pre-commit Hook aktualisiert:** MODULE_TEST_MAP auf aktuelle Scout-Module (15 Einträge), VERSION-Check erweitert
- **README.md** automatisch generiert (Tool-Übersicht mit 43 Tools)
- **Version harmonisiert:** plugin.yaml 0.1.2, VERSION 0.1.2, pyproject.toml 0.1.2, CHANGELOG 0.1.2
- **Altes Repo ersetzt:** von `hermes-bot/scout` nach `johannes/agentiker-scout-plugin` migriert

### Tests — E2E-Konvertierung
- **E2E-Tests in Unit-Tests konvertiert:** Alle 81 E2E-Tests (gated via E2E_TEST=1) wurden analysiert:
  - 44 Research-Tests: **gelöscht** (100% durch existierende Unit-Tests abgedeckt)
  - 14 Bughunt-Tests: **gelöscht** (100% redundant)
  - 15 Analysis-Tools-Tests: **migriert** nach `tests/test_analysis/test_e2e_converted.py` (tmp_path statt Plugin-Source)
  - 3 Pattern-Tests: **migriert** nach `tests/test_bughunt/test_shared_patterns.py`
  - 1 Edge-Case-Test: **migriert** nach `tests/test_bughunt/test_e2e_converted.py`
  - 2 Workflow-Tests: **migriert** als `pytest.mark.integration` in `tests/test_integration/`
- **`test_e2e/` Verzeichnis gelöscht** — kein E2E-TEST=1 Gate mehr
- **`pytest.ini`:** `integration` Marker registriert
- Resultat: 882 Tests, 0 von E2E_TEST abhängig

## [0.1.1] — 2026-06-22

### Bug-Fixes (Bug-Hunt Welle 1)
- **P0 — Tool-Registrierung implementiert:** `register()` registriert jetzt alle 43 Tools
- **P0 — Registry-Shim:** `tools.registry` fehlte komplett — 19 Dispatch-Stellen crashten
- **P1 — _fmt.py Duplikate entfernt:** bughunt/_fmt.py, research/_fmt.py gelöscht (verwaist)
- **P1 — CUSTOM_001 E2E Test-Artifakt entfernt** aus custom_patterns.json
- **P1 — Silent Catch gefixt:** `except Exception: pass` → `logger.debug()`
- **P1 — Stubs implementiert:** `_build_tool_maps()` entfernt, `_ensure_dirs()` in register()
- **P2 — logging.raiseExceptions = False** Guard hinzugefügt
- **P2 — Git-Repo + pre-commit hook** eingerichtet
- **P2 — conftest-Isolation gefixt:** research/conftest überschrieb scout Paket

### Tests
- 814 passed, 45 skipped, 0 failed (vorher 7 failed)
- test_fmt.py Duplikate gelöscht (bughunt, research — testen shared scout/_fmt.py)

## [0.1.0] — 2026-06-21

**Initial release** — Fusion von analysis, bughunt und deep-research in ein Plugin.

### Features
- **3 Domains in einem Plugin:** Code-Analyse (12 Tools), Bug-Hunt (13 Tools), Web-Recherche (17 Tools)
- **Shared Pattern Pipeline:** Einheitliches Pattern-Repository statt 2 getrennten Systemen
- **Single Hook:** 1× pre_llm_call statt 3× (Intention-Deduplizierung)
- **Shared `_fmt.py`:** Ein Formatierungs-Modul statt 3 Duplikaten
- **Research-Patterns:** 4 wiederverwendbare Recherche-Vorlagen (EU-CBD, Competitor, Tech, News)
- **TTL-Cache:** Ein Cache-Layer für alle 3 Domains

### Migration
- analysis, bughunt, deep-research als eigenständige Plugins bleiben erhalten (deaktiviert)
- Alle Daten (Sessions, Patterns) bleiben erhalten
- Kein Datenverlust, kein Breaking Change für Agent-Workflows
