"""R7-06: Abdeckung einer Teilfrage haengt nicht am Dedupe der Fundstelle.

Deckt eine Seite zwei Teilfragen mit derselben Passage ab, verschluckt
_merge_findings den zweiten Text. Die Teilfrage galt dann als Luecke, die
Recherche endete ``partial`` und Runde 2 lief fuer eine beantwortete Frage.
"""

from scout.research.fetcher import Fetcher, Page, SearchHit
from scout.research.orchestrator import run_research
from scout.research.planner import ResearchPlan

Q1 = "postgres tuning shared buffers"
Q2 = "postgres tuning wal archiving"


def _plan(rounds: int = 1) -> ResearchPlan:
    return ResearchPlan(
        query="hauptfrage postgres tuning",
        depth=3,
        max_sources=10,
        sub_queries=[Q1, Q2],
        rounds=rounds,
        per_query_limit=5,
    )


def test_one_page_can_cover_two_subqueries():
    both = "Postgres tuning betrifft shared buffers und wal archiving gleichermassen. " * 10
    page = Page(url="https://y/1", title="both", status=200, content=both)
    fetcher = Fetcher(
        search_fn=lambda query, limit: [SearchHit(url=page.url, title="both")],
        scrape_fn=lambda url: page,
    )
    outcome = run_research("hauptfrage postgres tuning", depth=3,
                           fetcher=fetcher, plan=_plan())
    assert outcome.gaps == []
    assert outcome.error == ""
    assert len(outcome.findings) == 1  # Text-Dedupe bleibt


def test_gap_still_reported_when_page_misses_the_terms():
    only_q1 = "Postgres tuning der shared buffers ist wichtig. " * 10
    pages = {
        "https://x/1": Page(url="https://x/1", title="q1", status=200, content=only_q1),
    }

    def search(query, limit):
        if query == Q1:
            return [SearchHit(url="https://x/1", title="q1")]
        return []

    fetcher = Fetcher(search_fn=search, scrape_fn=lambda url: pages[url])
    outcome = run_research("hauptfrage postgres tuning", depth=3,
                           fetcher=fetcher, plan=_plan())
    assert outcome.gaps == [f"keine Fundstelle fuer Teilfrage: {Q2}"]


def test_round_two_closes_the_remaining_gap():
    q1_page = Page(url="https://x/1", title="q1", status=200,
                   content="Postgres tuning der shared buffers ist wichtig. " * 10)
    q2_page = Page(url="https://x/2", title="q2", status=200,
                   content="Postgres tuning der wal archiving einstellung ist wichtig. " * 10)
    pages = {"https://x/1": q1_page, "https://x/2": q2_page}

    calls = {"n": 0}

    def search(query, limit):
        calls["n"] += 1
        if query == Q1:
            return [SearchHit(url="https://x/1", title="q1")]
        # Q2 liefert erst in Runde 2 (der 3. Suchaufruf)
        if query == Q2 and calls["n"] > 2:
            return [SearchHit(url="https://x/2", title="q2")]
        return []

    fetcher = Fetcher(search_fn=search, scrape_fn=lambda url: pages[url])
    outcome = run_research("hauptfrage postgres tuning", depth=4,
                           fetcher=fetcher, plan=_plan(rounds=2))
    assert outcome.rounds_run == 2
    assert outcome.gaps == []
