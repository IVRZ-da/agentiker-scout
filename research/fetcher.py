"""Zugriff auf eine Firecrawl-Instanz (self-hosted).

Bewusst schlank: nur ``urllib`` aus der Standardbibliothek, kein zusaetzliches
Dependency. Fehler werden zu leeren Ergebnissen degradiert — eine Recherche
soll nicht abstuerzen, weil die Suchmaschine gerade nicht antwortet; der
Aufrufer entscheidet, ob das ein Fehler ist.
"""
from __future__ import annotations

import json
import logging
import math
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://127.0.0.1:3002"
ENV_BASE_URL = "SCOUT_FIRECRAWL_URL"
ENV_TIMEOUT = "SCOUT_FIRECRAWL_TIMEOUT"

DEFAULT_TIMEOUT = 8.0
DEFAULT_RETRIES = 2
BACKOFF_BASE = 1.5
# Gesamtbudget pro URL (R8-D-08): die Retry-Kette kostete mit 25 s Timeout
# 3x25 s + 2,5 s Backoff = 77,5 s pro URL. Jetzt deckelt eine Deadline die
# Summe aller Versuche; der Timeout je Versuch wird auf das Restbudget gekappt.
DEFAULT_BUDGET = 20.0
ENV_BUDGET = "SCOUT_FIRECRAWL_BUDGET"

# R21-C2: eine Antwort wird nur bis hierher in den Speicher geholt. Ohne Deckel
# kostete ein 40-MB-Body 330 MB RSS (gemessen), weil ``response.read()`` alles
# auf einmal liest und die Kappung auf 20 000 Zeichen erst danach greift.
MAX_BODY_BYTES = 8_000_000
# R21-C3: Stueckelung der Leseschleife. Der Socket-Timeout deckte nur EINEN
# Read: ein Server mit 1 Byte pro 0,35 s hielt den Aufruf 34,3 s bei einem
# Budget von 2 s. Zwischen den Stuecken wird die Deadline geprueft.
READ_CHUNK_BYTES = 65_536


def _read_body(response, deadline: float) -> tuple[bytes, str]:
    """R21-C2/C3: Antwort-Body mit Groessen- und Zeitdeckel lesen.

    Rueckgabe ``(bytes, grund)``; ``grund`` ist ``""``, ``"body_too_large"``
    oder ``"body_timeout"``. Vor jedem Stueck wird die Gesamtfrist geprueft —
    ein Troepfel-Server liefert zwar regelmaessig Daten (der Socket-Timeout
    greift also nie), das Budget wird aber trotzdem eingehalten.
    """
    chunks: list[bytes] = []
    total = 0
    # ``read(n)`` blockiert bis n Bytes oder EOF — bei einem Troepfel-Server
    # kommen laufend Bytes, der Socket-Timeout greift nie, und die Frist wird
    # erst NACH dem Read geprueft (gemessen: 34,3 s). ``read1`` kehrt zurueck,
    # sobald etwas da ist; damit greift die Deadline zwischen den Stuecken.
    reader = getattr(response, "read1", None) or response.read
    while True:
        if time.monotonic() > deadline:
            return b"", "body_timeout"
        chunk = reader(READ_CHUNK_BYTES)
        if not chunk:
            return b"".join(chunks), ""
        total += len(chunk)
        if total > MAX_BODY_BYTES:
            return b"", "body_too_large"
        chunks.append(chunk)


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


def _env_positive_float(name: str, default: float, *, minimum: float = 0.1,
                        maximum: float = 3600.0) -> float:
    """Positiven Zahlenwert aus der Umgebung lesen (R13-04).

    ``float(os.environ[...])`` akzeptierte ``nan``, ``inf``, ``0`` und negative
    Werte. ``nan`` vergiftet jede Deadline-Rechnung (jeder Vergleich ist False,
    die Retry-Schleife laeuft ohne Abbruch), ``0``/negativ macht aus dem
    Timeout ein sofortiges Scheitern. Ungueltige Werte fallen mit Warnung auf
    den Default zurueck; zu grosse werden auf ``maximum`` gedeckelt.
    """
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError):
        logger.warning("%s ungueltig (%r), Default %s verwendet", name, raw, default)
        return default
    if not math.isfinite(value) or value < minimum:
        logger.warning(
            "%s ausserhalb des gueltigen Bereichs (%r, erlaubt %s..%s), Default %s verwendet",
            name, raw, minimum, maximum, default,
        )
        return default
    if value > maximum:
        logger.warning("%s zu gross (%r), auf %s gedeckelt", name, raw, maximum)
        return maximum
    return value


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

    R8-D-06: derselbe Fall, nur mit *nicht-leerer* metadata ohne ``statusCode``
    (z. B. nur ``title``) — vorher 0/Fehler, obwohl die Seite geladen war.
    Fehlend heisst jetzt ebenfalls 200; nur *explizit* ungueltige Werte
    (``0``, ``"abc"``, ``bool``) bleiben Fehler.
    """
    if not meta:
        return 200, ""
    raw = meta.get("statusCode")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return 200, ""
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
    # R8-D-07: Ursache maschinenlesbar ("" bei Erfolg, sonst z. B.
    # "http_404", "timeout", "bad_json", "no_answer"). Bewusst ohne
    # compare: die Gleichheit alter Tests bleibt unveraendert.
    reason: str = field(default="", compare=False)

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
                "chars": len(self.content), "error": self.error,
                "reason": self.reason}


@dataclass
class Fetcher:
    """Firecrawl-Client mit Retry.

    ``search_fn``/``scrape_fn`` sind injizierbar, damit Tests ohne Netzwerk
    laufen und der Orchestrator gegen Fehler getestet werden kann.
    """

    base_url: str = ""
    timeout: float = DEFAULT_TIMEOUT
    retries: int = DEFAULT_RETRIES
    budget: float = DEFAULT_BUDGET
    search_fn: object | None = None
    scrape_fn: object | None = None
    calls: list[str] = field(default_factory=list)
    # R8-D-07: letzter Fehlergrund von ``_post`` — Suchtreffer haben kein
    # Page-Objekt, der Aufrufer soll trotzdem 404 von Timeout trennen koennen.
    last_error: str = field(default="", compare=False, repr=False)

    def __post_init__(self) -> None:
        if not self.base_url:
            self.base_url = os.environ.get(ENV_BASE_URL, DEFAULT_BASE_URL).rstrip("/")
        if self.timeout == DEFAULT_TIMEOUT:
            # R13-04: nan/inf/0/negativ sind keine Timeouts — _env_positive_float
            # faellt mit Warnung auf den Default zurueck statt sie zu uebernehmen.
            self.timeout = _env_positive_float(ENV_TIMEOUT, DEFAULT_TIMEOUT, maximum=300.0)
        if self.budget == DEFAULT_BUDGET:
            self.budget = _env_positive_float(ENV_BUDGET, DEFAULT_BUDGET, maximum=3600.0)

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
        if not isinstance(raw, list) or not raw:
            # R22-D1: Firecrawl antwortet auch bei toter Suche mit HTTP 200 und
            # leerem ``data`` (warning „No search results found"). Ohne diesen
            # Marker waere die Nullrunde von einem Transportfehler nicht zu
            # unterscheiden und der Orchestrator meldete pauschal "nicht
            # erreichbar".
            warn = data.get("warning") if isinstance(data, dict) else None
            self.last_error = "empty_result" + (f": {str(warn)[:120]}" if warn else "")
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
        if not hits:
            self.last_error = "empty_result"
        return hits[:limit]

    def scrape(self, url: str) -> Page:
        self.calls.append(f"scrape:{url}")
        if self.scrape_fn is not None:
            result = self.scrape_fn(url)
            return result if isinstance(result, Page) else Page(url=url, error="leer")

        data = self._post("/v1/scrape", {"url": url, "formats": ["markdown"]})
        if data is None:
            # R8-D-07: Grund mitgeben (self.last_error aus _post), damit der
            # Report 404 von Timeout/JSON-Fehler unterscheiden kann. Der
            # Fehlertext bleibt aus Kompatibilitaetsgruenden gleich.
            return Page(url=url, error="keine Antwort",
                        reason=self.last_error or "no_answer")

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
        """POST gegen Firecrawl; ``None`` plus ``self.last_error`` bei Fehler.

        R8-D-07: Der Grund wird klassifiziert (``http_<code>``, ``timeout``,
        ``bad_json``, ``no_answer``) und in ``self.last_error`` abgelegt —
        vorher warfen alle Zweige nur ``None``, 404 und Timeout waren fuer den
        Aufrufer ununterscheidbar.

        R8-D-08: Gesamtbudget pro Aufruf (``self.budget``). Der Timeout je
        Versuch ist auf das Restbudget gekappt, Retries gibt es nur bei
        Timeout, 429 und 5xx — ein 4xx ist nicht wiederholbar. Damit kostet
        ein toter Endpunkt hoechstens ``budget`` Sekunden statt 77,5 s.
        """
        body = json.dumps(payload).encode("utf-8")
        url = f"{self.base_url}{path}"
        deadline = time.monotonic() + max(1.0, float(self.budget))
        reason = "no_answer"
        last_error = ""
        self.last_error = ""

        for attempt in range(self.retries + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            attempt_timeout = max(0.5, min(self.timeout, remaining))
            request = urllib.request.Request(
                url, data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=attempt_timeout) as response:
                    raw, body_reason = _read_body(response, deadline)
                    if body_reason == "body_too_large":
                        reason = body_reason
                        self.last_error = reason
                        logger.warning("firecrawl %s: Antwort groesser als %d Byte",
                                       path, MAX_BODY_BYTES)
                        return None
                    if body_reason == "body_timeout":
                        # Der Server liefert, aber zu langsam fuer das Budget.
                        # Ein weiterer Versuch startet nur, wenn noch Zeit ist.
                        reason = body_reason
                        self.last_error = reason
                        last_error = f"Body nicht innerhalb von {self.budget:.1f}s gelesen"
                        logger.warning("firecrawl %s: %s", path, reason)
                        continue
                    try:
                        data = json.loads(raw.decode("utf-8"))
                    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                        reason = "bad_json"
                        self.last_error = reason
                        logger.warning("firecrawl %s: ungueltiges JSON (%s)", path, exc)
                        return None
                    self.last_error = ""
                    return data
            except urllib.error.HTTPError as exc:
                reason = f"http_{exc.code}"
                last_error = f"HTTP {exc.code}"
                # 4xx ausser 429 sind nicht wiederholbar
                if 400 <= exc.code < 500 and exc.code != 429:
                    logger.warning("firecrawl %s: %s (kein Retry)", path, last_error)
                    self.last_error = reason
                    return None
            except TimeoutError as exc:
                reason = "timeout"
                last_error = f"{type(exc).__name__}: {exc}"
            except urllib.error.URLError as exc:
                inner = getattr(exc, "reason", exc)
                reason = "timeout" if isinstance(inner, TimeoutError) else "no_answer"
                last_error = f"URLError: {inner}"
            except OSError as exc:
                reason = "no_answer"
                last_error = f"{type(exc).__name__}: {exc}"

            if attempt < self.retries:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(BACKOFF_BASE ** attempt, remaining))

        self.last_error = reason
        logger.warning("firecrawl %s endgueltig fehlgeschlagen (%s): %s",
                       path, reason, last_error)
        return None
