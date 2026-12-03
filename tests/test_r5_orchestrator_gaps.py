"""R5-04: Die Lueckenpruefung verglich Teilfragen gegen die Hauptfrage.

Jedes Finding trug `plan.query` in `f.query`, geprueft wurde aber
`sub_query in f.query` — jede Teilfrage galt damit als Luecke, jede Recherche
endete `partial`. Die Tests arbeiten mit einem injizierten Fetcher, kein Netz.
"""

import hashlib

from scout.research.fetcher import Fetcher, Page, SearchHit
from scout.research.orchestrator import _gap_messages, run_research
from scout.research.planner import build_plan


def _fetcher(skip_query: str = ""):
    pages: dict[str, Page] = {}

    def search_fn(query: str, limit: int):
        if skip_query and skip_query.strip().lower() == query.strip().lower():
            return []
        url = "https://example.com/" + hashlib.md5(query.encode()).hexdigest()[:10]
        pages[url] = Page(
            url=url,
            title=query,
            status=200,
            content=(
                f"Zur Frage {query} gibt es eine belastbare Antwort. "
                f"Die Quelle beschreibt {query} im Detail und nennt Zahlen. "
                f"Fuer {query} gilt das im Folgenden beschriebene Verhalten. "
            ) * 6,
        )
        return [SearchHit(url=url, title=query)]

    def scrape_fn(url: str):
        return pages.get(url) or Page(url=url, status=404, content="")

    return Fetcher(search_fn=search_fn, scrape_fn=scrape_fn)


class TestGapDetection:
    def test_covered_sub_queries_are_not_gaps(self) -> None:
        plan = build_plan("Next.js caching", depth=3)
        outcome = run_research("Next.js caching", depth=3, fetcher=_fetcher(), plan=plan)
        assert outcome.findings, "Testaufbau liefert keine Fundstellen"
        assert outcome.gaps == [], f"erfundene Luecken: {outcome.gaps}"

    def test_real_gap_is_still_reported(self) -> None:
        plan = build_plan("Next.js caching", depth=3)
        skip = plan.sub_queries[-1]
        outcome = run_research(
            "Next.js caching", depth=3, fetcher=_fetcher(skip_query=skip), plan=plan
        )
        assert any(skip in gap for gap in outcome.gaps), (
            f"leere Teilfrage {skip!r} fehlt in {outcome.gaps}"
        )

    def test_gap_check_uses_finding_query(self) -> None:
        plan = build_plan("Docker Buildkit cache mounts", depth=1)

        class F:
            query = plan.sub_queries[0]

        assert _gap_messages(plan, [F()]) == []

    def test_gap_check_does_not_match_unrelated_query(self) -> None:
        plan = build_plan("Docker Buildkit cache mounts", depth=1)

        class F:
            query = "voellig anderes thema"

        assert _gap_messages(plan, [F()]) == [
            f"keine Fundstelle fuer Teilfrage: {plan.sub_queries[0]}"
        ]
