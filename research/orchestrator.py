"""Fuehrt eine Recherche aus: suchen, lesen, extrahieren, Luecken nachfassen.

Der Orchestrator liefert *Material* (Fundstellen mit Quellenbezug), keine
Prosa-Zusammenfassung. Die Synthese bleibt beim Modell — es sieht die
Fundstellen und kann sie gewichten, statt eine vorformatierte Meinung zu
uebernehmen.
"""
from __future__ import annotations

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from .fetcher import Fetcher, Page, SearchHit
from .planner import ResearchPlan, build_plan

logger = logging.getLogger(__name__)

MAX_WORKERS = 6
MIN_CONTENT_CHARS = 200
SENTENCE_MAX_CHARS = 400
FINDINGS_PER_PAGE = 4

#: R22-D1: Pause vor dem einmaligen Nachfassen, wenn eine Suchrunde leer
#: zurueckkommt (Engine kurz gesperrt/Timeout). Tests setzen den Wert auf 0.
SEARCH_RETRY_DELAY = 2.0


@dataclass
class Finding:
    """Eine Fundstelle mit Quellenbezug."""

    text: str
    sources: list[str] = field(default_factory=list)
    query: str = ""

    def as_dict(self) -> dict:
        return {"finding": self.text, "sources": list(self.sources), "query": self.query}


@dataclass
class Outcome:
    """Ergebnis eines Recherche-Laufs."""

    query: str
    plan: ResearchPlan
    findings: list[Finding] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    rounds_run: int = 0
    pages_read: int = 0
    pages_failed: int = 0
    error: str = ""
    #: R19-D3: Anzahl der Quellen, die der ``max_sources``-Deckel entfernt hat.
    sources_truncated: int = 0

    @property
    def ok(self) -> bool:
        return not self.error and bool(self.findings)

    def as_dict(self) -> dict:
        return {
            "query": self.query,
            "findings": [f.as_dict() for f in self.findings],
            "sources": list(self.sources),
            "sources_truncated": self.sources_truncated,
            "gaps": list(self.gaps),
            "rounds_run": self.rounds_run,
            "pages_read": self.pages_read,
            "pages_failed": self.pages_failed,
            "error": self.error,
        }


def _stem(word: str) -> str:
    """Sehr leichtes Stemming fuer den Relevanzvergleich (D-02).

    ``caching``/``cached`` und ``defaults``/``default`` sind dieselbe Sache;
    ohne Angleich verfehlte die Mindestueberlappung echte Fundstellen. Nur
    ASCII, damit deutsche Komposita/Plurale unangetastet bleiben.
    """
    if not word.isascii():
        return word
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) - len(suffix) >= 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _terms(text: str) -> set[str]:
    """Inhaltswoerter fuer den Relevanzvergleich (bewusst simpel, kein NLP).

    D-02: Vergleichs-/Fuellwoerter ("gegen", "vergleich") standen hier als
    Inhaltsterm drin. Sie trafen beliebigen Alltagstext und liessen eine
    Teilfrage als gedeckt gelten, obwohl nur ein Stichwort zufaellig vorkam.
    """
    stop = {
        "der", "die", "das", "und", "oder", "ist", "sind", "ein", "eine", "für",
        "the", "and", "or", "is", "are", "a", "an", "to", "of", "in", "on", "for",
        "mit", "von", "bei", "wie", "was", "wer", "wann", "wo", "im", "den",
        "gegen", "vergleich", "vergleichen", "verglichen", "versus", "vs",
        "statt", "besser", "unterschied", "unterschiede", "compare", "compared",
        # R8-15: Fuellwoerter, die als ASCII-Variante/Verbform durch die Liste
        # fielen und die (damals anteilige) Mindestueberlappung unerreichbar
        # machten — eine normale Frage hat damit 2 bis 4 Begriffe zu viel.
        "sich", "fuer", "fur", "über", "ueber", "mehr", "als", "auch", "nicht",
        "nach", "aus", "dem", "des", "zum", "zur", "kann", "können", "wird",
        "werden", "hat", "haben", "gibt", "es", "zwischen", "durch", "nur",
        "sehr", "diese", "dieser", "dieses", "welche", "welcher", "dass",
        "what", "which", "how", "why", "does", "do", "with", "from", "by",
        "as", "at", "that", "this", "these", "it", "its", "be", "can", "should",
    }
    words = re.findall(r"[A-Za-zÄÖÜäöüß][\wäöüß-]{2,}", text.lower())
    return {_stem(w) for w in words if w not in stop}


#: Mindestzahl gemeinsamer Fragebegriffe fuer eine Fundstelle (D-02, R8-15):
#: ein einzelnes zufaelliges Stichwort reicht nicht, zwei sind eine Fundstelle.
MIN_OVERLAP = 2


def _min_overlap(wanted: set[str]) -> int:
    """Mindestzahl gemeinsamer Begriffe fuer eine echte Fundstelle.

    R8-15: Die Schwelle war ``ceil(0.5 * len(wanted))`` — bei einer normalen
    Frage mit 8 bis 12 Inhaltswoertern verlangte das 4 bis 6 gemeinsame Begriffe
    in EINEM Satz. Weil sonst kein Satz so viele Fragebegriffe traegt, lieferte
    ``research_auto`` fuer relevante Seiten 0 Fundstellen plus Fehler
    (gemessen: 3 von 4 realistischen Fragen).

    Ein fester Wert trennt die beiden Faelle sauber: ein zufaelliges Stichwort
    (1 Treffer) ist keine Fundstelle, zwei gemeinsame Fragebegriffe sind eine.
    """
    if not wanted:
        return 0
    return 1 if len(wanted) == 1 else MIN_OVERLAP


#: Navigation, Cookie-Hinweise und Call-to-Actions sind keine Fundstellen.
BOILERPLATE = (
    "learn more", "read more", "skip to", "cookie", "privacy policy",
    "subscribe", "sign in", "log in", "newsletter", "share this",
    "click here", "all rights reserved", "javascript is disabled",
    "we use cookies", "accept all", "follow us",
)


def _is_boilerplate(sentence: str) -> bool:
    """True fuer Navigations-/Werbetext, der inhaltlich nichts beitraegt."""
    lowered = sentence.lower()
    if any(phrase in lowered for phrase in BOILERPLATE):
        return True
    letters = sum(ch.isalpha() for ch in sentence)
    if letters == 0:
        return True
    # Viele Klammern/Doppelpunkte deuten auf Menue- oder Breadcrumb-Reste
    noise = sum(sentence.count(ch) for ch in "[]{}()|/\\:•→»")
    return noise / max(1, len(sentence)) > 0.08


def _sentences(content: str) -> list[str]:
    """Zerlegt Markdown/Text grob in Saetze und wirft Navigation weg."""
    cleaned = re.sub(r"```.*?```", " ", content, flags=re.S)
    cleaned = re.sub(r"[#*_>`|-]{1,}", " ", cleaned)
    cleaned = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", cleaned)
    parts = re.split(r"(?<=[.!?])\s+|\n{2,}", cleaned)
    out = []
    for part in parts:
        text = re.sub(r"\s+", " ", part).strip()
        if not 40 <= len(text) <= SENTENCE_MAX_CHARS:
            continue
        if _is_boilerplate(text):
            continue
        out.append(text)
    return out


def extract_findings(page: Page, query: str, limit: int = FINDINGS_PER_PAGE) -> list[Finding]:
    """Zieht die relevantesten Saetze einer Seite zur Frage heraus."""
    if not page.content:
        return []

    wanted = _terms(query)
    if not wanted:
        return []

    min_overlap = _min_overlap(wanted)
    scored: list[tuple[float, str]] = []
    for sentence in _sentences(page.content):
        overlap = wanted & _terms(sentence)
        # D-02: Ein einzelnes zufaelliges Stichwort ("Speicherverbrauch" in
        # einem Messwerkzeug-Artikel) ist keine Fundstelle zur Frage.
        if len(overlap) < min_overlap:
            continue
        # Anteil abgedeckter Fragebegriffe, leicht belohnt fuer laengere Ueberlappung
        score = len(overlap) / len(wanted) + 0.05 * len(overlap)
        scored.append((score, sentence))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [
        Finding(text=text, sources=[page.url], query=query)
        for _score, text in scored[:limit]
    ]


def _merge_findings(existing: list[Finding], new: list[Finding]) -> None:
    """Fuegt Fundstellen zusammen und dedupliziert nach Textanfang."""
    seen = {f.text[:80].lower() for f in existing}
    for finding in new:
        key = finding.text[:80].lower()
        if key in seen:
            # gleiche Aussage: Quelle ergaenzen statt Dublette anlegen
            for known in existing:
                if known.text[:80].lower() == key:
                    known.sources.extend(
                        url for url in finding.sources if url not in known.sources
                    )
                    break
            continue
        seen.add(key)
        existing.append(finding)


def _search_round(
    fetcher: Fetcher,
    queries: list[str],
    per_query_limit: int,
    outcome: Outcome,
    attribution: dict[str, list[str]] | None = None,
) -> list[SearchHit]:
    """Sucht alle Teilfragen und sammelt eindeutige Treffer.

    R5-04: ``attribution`` merkt sich je URL, welche Teilfrage sie gefunden hat.
    Ohne diese Zuordnung konnte spaeter nicht entschieden werden, welche
    Teilfrage als abgedeckt gilt — jedes Finding trug nur die Hauptfrage.
    """
    hits: list[SearchHit] = []
    seen: set[str] = set()
    for query in queries:
        for hit in fetcher.search(query, limit=per_query_limit):
            if attribution is not None:
                bucket = attribution.setdefault(hit.url, [])
                if query not in bucket:
                    bucket.append(query)
            if hit.url in seen:
                continue
            seen.add(hit.url)
            hits.append(hit)
    return hits


def _gap_messages(plan: "ResearchPlan", findings: list[Finding],
                  covered_queries: set[str] | None = None) -> list[str]:
    """Teilfragen ohne Fundstelle — gegen die Query der Fundstelle verglichen.

    R5-04: Vorher stand hier ``sub_query in f.query``, waehrend ``f.query``
    immer ``plan.query`` war. Jede Teilfrage galt damit als Luecke, jede
    Recherche endete ``partial`` und die zweite Runde jagte Phantomluecken.

    R7-06: ``_merge_findings`` dedupliziert nach ``text[:80]``. Deckt eine
    Seite zwei Teilfragen mit derselben Passage ab, faellt der zweite Fund weg
    — seine Attribution aber auch, und eine beantwortete Frage galt als Luecke.
    ``covered_queries`` haelt fest, fuer welche Teilfragen es eine Passage gab,
    unabhaengig davon, ob der Text im Ergebnis noch existiert.

    R8-D-20: Die Deckung ist exakt (nach ``strip().lower()``). Vorher galt auch
    ``key in covered_query`` — und weil alle Teilfragen die Hauptfrage als
    Praefix tragen, deckte eine gedeckte *laengere* Schwester-Teilfrage die
    kuerzere mit ab, fuer die es keine Passage gab. Die Substring-Regel war fuer
    "Teilfrage steckt in der Fundstellen-Query" gedacht; Fundstellen tragen aber
    exakt die Teilfrage, ueber die sie gefunden wurden (siehe
    ``extract_findings``/``covered_queries``), eine Praefix-Deckung gibt es
    fachlich nicht. Preis: im Zweifel eine Luecke mehr (zweite Runde).
    """
    covered: set[str] = {
        str(getattr(finding, "query", "") or "").strip().lower()
        for finding in findings
    }
    covered.update(str(query).strip().lower() for query in (covered_queries or ()))
    covered.discard("")
    gaps: list[str] = []
    for sub_query in plan.sub_queries:
        key = sub_query.strip().lower()
        if not key:
            continue
        # Nur echte Deckung. NICHT ``key in query``: die Hauptfrage ist
        # Substring fast jeder Teilfrage, und Schwester-Teilfragen sind
        # Praefixe voneinander (R8-D-20).
        if key in covered:
            continue
        gaps.append(f"keine Fundstelle fuer Teilfrage: {sub_query}")
    return gaps


def _read_pages(fetcher: Fetcher, hits: list[SearchHit], outcome: Outcome) -> list[Page]:
    """Laedt Treffer parallel und extrahiert Fundstellen."""
    pages: list[Page] = []
    if not hits:
        return pages

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(fetcher.scrape, hit.url): hit for hit in hits}
        for future in as_completed(futures):
            try:
                page = future.result()
            except Exception as exc:  # noqa: BLE001 - ein kaputter Scrape stoppt nicht alles
                logger.warning("scrape fehlgeschlagen: %s", exc)
                outcome.pages_failed += 1
                continue
            if page.ok and len(page.content) >= MIN_CONTENT_CHARS:
                pages.append(page)
                outcome.pages_read += 1
            else:
                outcome.pages_failed += 1
    return pages


def _search_failure_reason(fetcher: Fetcher) -> str:
    """Grund einer leeren Suchrunde, unterscheidbar nach Ursache (R22-D1).

    ``empty_result`` heisst: Firecrawl hat geantwortet (HTTP 200), aber 0
    Treffer geliefert — die Engines (SearXNG/DDG) sind still. Alles andere
    ist ein Transportfehler (``timeout``, ``http_5xx`` ...) und bedeutet
    Firecrawl selbst ist nicht erreichbar. Vorher stand fuer beides
    "Firecrawl nicht erreichbar oder leere Suche" in derselben Meldung.
    """
    reason = str(getattr(fetcher, "last_error", "") or "unbekannt")
    if reason.startswith("empty_result"):
        detail = reason.split(": ", 1)[1] if ": " in reason else ""
        return "leere Suche, Firecrawl lieferte 0 Treffer" + (
            f" ({detail})" if detail else ""
        )
    return f"Firecrawl nicht erreichbar ({reason})"


def run_research(
    query: str,
    depth: int = 3,
    max_sources: int = 10,
    fetcher: Fetcher | None = None,
    plan: ResearchPlan | None = None,
) -> Outcome:
    """Fuehrt die Recherche aus.

    depth>=4 plant eine zweite Runde ein, die gezielt die Luecken der ersten
    Runde nachfasst (Teilfragen ohne Treffer, zu wenige Quellen).
    """
    fetcher = fetcher or Fetcher()
    plan = plan or build_plan(query, depth=depth, max_sources=max_sources)
    outcome = Outcome(query=plan.query, plan=plan)

    attribution: dict[str, list[str]] = {}
    hits = _search_round(
        fetcher, plan.sub_queries, plan.per_query_limit, outcome, attribution
    )
    if not hits:
        # R22-D1: Eine leere Suchrunde kann ein kurzer Ausfall sein (Engine
        # gesperrt, Timeout). Einmal mit Pause nachfassen, erst dann abbrechen.
        if SEARCH_RETRY_DELAY > 0:
            time.sleep(SEARCH_RETRY_DELAY)
        hits = _search_round(
            fetcher, plan.sub_queries, plan.per_query_limit, outcome, attribution
        )
    if not hits:
        outcome.error = f"keine Suchtreffer ({_search_failure_reason(fetcher)})"
        outcome.gaps = list(plan.sub_queries)
        return outcome

    # R20-C5: der Plan kappt max_sources (1..50). Der Rohparameter tat es
    # nicht — -1 hob die Kappung auf, 1000 las 60 Seiten, 0 keine.
    pages = _read_pages(fetcher, hits[: plan.max_sources * 2], outcome)
    # R7-06: Abdeckung ist "es gab eine Passage zur Teilfrage", nicht "der Text
    # hat den Dedupe ueberlebt".
    covered_queries: set[str] = set()
    for page in pages:
        # R5-04: jede Fundstelle traegt die Teilfrage, ueber die sie gefunden wurde.
        for sub_query in attribution.get(page.url) or [plan.query]:
            new_findings = extract_findings(page, sub_query)
            if new_findings:
                covered_queries.add(sub_query)
            _merge_findings(outcome.findings, new_findings)

    outcome.sources = [
        {"url": page.url, "title": page.title, "relevance": 0.5}
        for page in pages
    ]

    # Teilfragen ohne Fundstelle sind eine Luecke
    covered = {s["url"] for s in outcome.sources}
    outcome.gaps = _gap_messages(plan, outcome.findings, covered_queries)

    outcome.rounds_run = 1

    # Zweite Runde: gezielt Luecken nachfassen
    if plan.rounds > 1 and outcome.gaps:
        gap_queries = [g.split(": ", 1)[-1] for g in outcome.gaps if ": " in g][:3]
        if gap_queries:
            extra_hits = _search_round(
                fetcher, gap_queries, plan.per_query_limit, outcome, attribution
            )
            extra_hits = [h for h in extra_hits if h.url not in covered]
            extra_pages = _read_pages(fetcher, extra_hits[: plan.max_sources], outcome)
            for page in extra_pages:
                for sub_query in attribution.get(page.url) or [plan.query]:
                    new_findings = extract_findings(page, sub_query)
                    if new_findings:
                        covered_queries.add(sub_query)
                    _merge_findings(outcome.findings, new_findings)
                outcome.sources.append(
                    {"url": page.url, "title": page.title, "relevance": 0.5}
                )
            outcome.rounds_run = 2
            # R5-04: nach der zweiten Runde neu bewerten — sonst bleiben
            # Laengen stehen, die Runde 2 gerade geschlossen hat.
            outcome.gaps = _gap_messages(plan, outcome.findings, covered_queries)

    # R19-D3: ``max_sources`` ist ein Deckel, kein Lesefaktor. Runde 1 liest bis
    # ``max_sources*2`` Seiten, Runde 2 bis ``max_sources`` weitere; ohne Kappung
    # lieferte ``max_sources=1`` drei Quellen und der Default 50 bis 150.
    # R21-C5: gekappt wird gegen ``plan.max_sources`` — der Rohparameter hob den
    # Deckel auf (1000 las 60 Seiten, -1 gar nichts), waehrend ``build_plan``
    # ohnehin auf 1..50 klemmt.
    if len(outcome.sources) > plan.max_sources:
        outcome.sources_truncated = len(outcome.sources) - plan.max_sources
        outcome.sources = outcome.sources[:plan.max_sources]

    if not outcome.findings:
        # R21-C4: "Seiten gelesen" war auch dann die Meldung, wenn keine einzige
        # Seite lesbar war (pages_read 0, pages_failed 5) — ein Netzausfall sah
        # wie eine leere Ausbeute aus.
        if outcome.pages_read:
            outcome.error = "Seiten gelesen, aber keine relevante Fundstelle extrahiert"
        else:
            grund = getattr(fetcher, "last_error", "") or "unbekannt"
            outcome.error = (
                f"keine Seite lesbar ({outcome.pages_failed} Fehlschlag/Fehlschlaege, "
                f"Grund: {grund})"
            )
    return outcome
