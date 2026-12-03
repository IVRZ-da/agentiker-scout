"""Zugriff auf eine Firecrawl-Instanz (self-hosted).

Bewusst schlank: nur ``urllib`` aus der Standardbibliothek, kein zusaetzliches
Dependency. Fehler werden zu leeren Ergebnissen degradiert — eine Recherche
soll nicht abstuerzen, weil die Suchmaschine gerade nicht antwortet; der
Aufrufer entscheidet, ob das ein Fehler ist.
"""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://127.0.0.1:3002"
ENV_BASE_URL = "SCOUT_FIRECRAWL_URL"
ENV_TIMEOUT = "SCOUT_FIRECRAWL_TIMEOUT"

DEFAULT_TIMEOUT = 25.0
DEFAULT_RETRIES = 2
BACKOFF_BASE = 1.5


def _as_float(value, default: float = 0.0) -> float:
    """Zahl oder Default — Suchfelder sind nicht typisiert (R7-S3-09).

    Firecrawl liefert ``score`` je nach Version als String, ``null`` oder
    punktuell als dict; ``float(item.get("score") or 0.0)`` brach dann die
    ganze ``search()`` ab statt den einen Treffer zu ueberspringen.
    """
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return default
    return default


def _status_from_metadata(meta: dict) -> tuple[int, str]:
    """HTTP-Status robust lesen (R7-24).

    ``int(meta.get("statusCode") or 200)`` hatte zwei Fehler: ``"abc"`` warf
    ValueError (die ganze Recherche brach ab), und ``0`` — der Wert, mit dem
    Firecrawl einen fehlgeschlagenen Fetch meldet — wurde per ``or`` zu 200 und
    damit zu ``Page.ok = True``. Rueckgabe: ``(status, fehler)``; bei
    fehlendem/ungueltigem Status ist der Fehler gesetzt und ``status`` 0.

    Sonderfall leere metadata (R5-23): Firecrawl liefert je nach Ziel gar
    keine — dann fehlt die Angabe, die Seite selbst war aber da. Das bleibt
    beim alten Verhalten (200), damit eine geladene Seite nicht als Fehler gilt.
    """
    if not meta:
        return 200, ""
    raw = meta.get("statusCode")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return 0, "Firecrawl lieferte keinen HTTP-Status"
    if isinstance(raw, bool):
        return 0, f"unlesbarer HTTP-Status: {raw!r}"
    try:
        status = int(str(raw).strip())
    except (TypeError, ValueError):
        return 0, f"unlesbarer HTTP-Status: {raw!r}"
    if status <= 0:
        return 0, f"ungueltiger HTTP-Status: {status}"
    return status, ""


@dataclass
class SearchHit:
    """Ein Suchtreffer."""

    url: str
    title: str = ""
    description: str = ""
    score: float = 0.0

    def as_dict(self) -> dict:
        return {"url": self.url, "title": self.title,
                "description": self.description, "score": self.score}


@dataclass
class Page:
    """Eine geladene Seite."""

    url: str
    title: str = ""
    content: str = ""
    status: int = 0
    error: str = ""

    @property
    def ok(self) -> bool:
        """True nur bei Inhalt, ohne Fehler und mit Erfolgsstatus.

        R5-42: 4xx/5xx galten als gelesene Quelle, weil der Status hier
        ungeprueft blieb — eine Fehlerseite (404-Text) wanderte als Beleg in
        die Recherche.
        """
        return bool(self.content) and not self.error and self.status < 400

    def as_dict(self) -> dict:
        return {"url": self.url, "title": self.title, "status": self.status,
                "chars": len(self.content), "error": self.error}


@dataclass
class Fetcher:
    """Firecrawl-Client mit Retry.

    ``search_fn``/``scrape_fn`` sind injizierbar, damit Tests ohne Netzwerk
    laufen und der Orchestrator gegen Fehler getestet werden kann.
    """

    base_url: str = ""
    timeout: float = DEFAULT_TIMEOUT
    retries: int = DEFAULT_RETRIES
    search_fn: object | None = None
    scrape_fn: object | None = None
    calls: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.base_url:
            self.base_url = os.environ.get(ENV_BASE_URL, DEFAULT_BASE_URL).rstrip("/")
        if self.timeout == DEFAULT_TIMEOUT:
            try:
                self.timeout = float(os.environ.get(ENV_TIMEOUT, DEFAULT_TIMEOUT))
            except ValueError:
                pass

    # -- oeffentliche API -------------------------------------------------

    def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        self.calls.append(f"search:{query}")
        if self.search_fn is not None:
            return list(self.search_fn(query, limit) or [])

        payload = {"query": query, "limit": limit}
        data = self._post("/v1/search", payload)
        if data is None:
            return []
        raw = data.get("data") if isinstance(data, dict) else None
        if isinstance(raw, dict):
            raw = raw.get("web") or raw.get("results") or []
        if not isinstance(raw, list):
            return []

        hits: list[SearchHit] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            url = (item.get("url") or "").strip()
            if not url:
                continue
            hits.append(SearchHit(
                url=url,
                title=str(item.get("title") or "")[:200],
                description=str(item.get("description") or item.get("markdown") or "")[:1000],
                score=_as_float(item.get("score")),
            ))
        return hits[:limit]

    def scrape(self, url: str) -> Page:
        self.calls.append(f"scrape:{url}")
        if self.scrape_fn is not None:
            result = self.scrape_fn(url)
            return result if isinstance(result, Page) else Page(url=url, error="leer")

        data = self._post("/v1/scrape", {"url": url, "formats": ["markdown"]})
        if data is None:
            return Page(url=url, error="keine Antwort")

        body = data.get("data") if isinstance(data, dict) else None
        if not isinstance(body, dict):
            return Page(url=url, error="unerwartete Antwort")

        # R5-23: Firecrawl liefert ``metadata`` je nach Ziel als Objekt, null
        # oder String. ``body.get("metadata", {}).get(...)`` warf dann
        # AttributeError — der Aufrufer meldete "keine Fundstelle", obwohl die
        # Seite geladen war. Immer ``or {}`` und nur dict weiterbenutzen.
        meta = body.get("metadata")
        if not isinstance(meta, dict):
            meta = {}
        # R7-24: Status robust lesen — "abc" warf ValueError, 0 wurde zu 200/ok.
        status, status_error = _status_from_metadata(meta)
        page = Page(
            url=url,
            title=str(meta.get("title") or "")[:200],
            content=str(body.get("markdown") or "")[:20000],
            status=status,
        )
        if status_error:
            page.error = status_error
        elif status >= 400:
            # R5-42: Fehlerseiten sind keine Quelle.
            page.error = f"HTTP {status}"
        return page

    # -- intern -----------------------------------------------------------

    def _post(self, path: str, payload: dict) -> dict | None:
        body = json.dumps(payload).encode("utf-8")
        url = f"{self.base_url}{path}"
        last_error = ""

        for attempt in range(self.retries + 1):
            request = urllib.request.Request(
                url, data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                last_error = f"HTTP {exc.code}"
                # 4xx ausser 429 sind nicht wiederholbar
                if 400 <= exc.code < 500 and exc.code != 429:
                    logger.warning("firecrawl %s: %s (kein Retry)", path, last_error)
                    return None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            except json.JSONDecodeError as exc:
                logger.warning("firecrawl %s: ungueltiges JSON (%s)", path, exc)
                return None

            if attempt < self.retries:
                time.sleep(BACKOFF_BASE ** attempt)

        logger.warning("firecrawl %s endgueltig fehlgeschlagen: %s", path, last_error)
        return None
