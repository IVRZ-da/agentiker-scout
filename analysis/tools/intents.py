"""Erlaubte Analyse-Intents — eine Quelle fuer Code und Schema (R9-05).

Der Trend-Filter kennt mehr Intents, als das ausgelieferte JSON-Schema
bewarb. Der Handler schrieb ``db``/``performance``/``security`` selbst in die
Historie, die Enum-Pruefung des Dispatchers wies sie aber ab — die eigene
Historie war ueber ``analysis(op="trend", intent=...)`` nicht abfragbar.

Deshalb liegt die Liste hier, und ``schemas.py`` setzt das Schema-Enum beim
Laden daraus. Wer einen Intent ergaenzt, aendert nur diese Datei.
"""

from __future__ import annotations

TREND_INTENTS: tuple[str, ...] = (
    "",
    "code",
    "architecture",
    "deadcode",
    "report",
    "db",
    "performance",
    "security",
    "bug",
    "web",
)
