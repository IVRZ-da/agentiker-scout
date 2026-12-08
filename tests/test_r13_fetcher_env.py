"""R13-04: Env-Grenzwerte fuer den Firecrawl-Fetcher.

``float(os.environ[...])`` nahm ``nan``, ``inf``, ``0`` und negative Werte an.
``nan`` vergiftet jede Deadline-Rechnung, ``0`` macht aus dem Timeout ein
sofortiges Scheitern. Beides muss mit Warnung auf den Default zurueckfallen.
"""
from __future__ import annotations

import pytest

from scout.research.fetcher import (
    DEFAULT_BUDGET,
    DEFAULT_TIMEOUT,
    ENV_BUDGET,
    ENV_TIMEOUT,
    Fetcher,
)


@pytest.mark.parametrize("raw", ["nan", "NaN", "inf", "-inf", "Infinity"])
def test_non_finite_timeout_falls_back(monkeypatch, caplog, raw):
    monkeypatch.setenv(ENV_TIMEOUT, raw)
    with caplog.at_level("WARNING"):
        client = Fetcher()
    assert client.timeout == DEFAULT_TIMEOUT
    assert any(ENV_TIMEOUT in rec.message for rec in caplog.records), caplog.text


@pytest.mark.parametrize("raw", ["0", "-1", "-0.5", "0.0"])
def test_non_positive_timeout_falls_back(monkeypatch, caplog, raw):
    monkeypatch.setenv(ENV_TIMEOUT, raw)
    with caplog.at_level("WARNING"):
        client = Fetcher()
    assert client.timeout == DEFAULT_TIMEOUT
    assert any(ENV_TIMEOUT in rec.message for rec in caplog.records), caplog.text


def test_garbage_timeout_falls_back(monkeypatch):
    monkeypatch.setenv(ENV_TIMEOUT, "abc")
    assert Fetcher().timeout == DEFAULT_TIMEOUT


def test_empty_timeout_falls_back(monkeypatch):
    monkeypatch.setenv(ENV_TIMEOUT, "   ")
    assert Fetcher().timeout == DEFAULT_TIMEOUT


def test_valid_timeout_is_used(monkeypatch):
    monkeypatch.setenv(ENV_TIMEOUT, "12.5")
    assert Fetcher().timeout == 12.5


def test_oversized_timeout_is_capped(monkeypatch):
    monkeypatch.setenv(ENV_TIMEOUT, "100000")
    assert Fetcher().timeout == 300.0


@pytest.mark.parametrize("raw", ["nan", "0", "-3"])
def test_budget_gets_same_treatment(monkeypatch, raw):
    monkeypatch.setenv(ENV_BUDGET, raw)
    assert Fetcher().budget == DEFAULT_BUDGET


def test_valid_budget_is_used(monkeypatch):
    monkeypatch.setenv(ENV_BUDGET, "45")
    assert Fetcher().budget == 45.0


def test_explicit_argument_wins_over_env(monkeypatch):
    monkeypatch.setenv(ENV_TIMEOUT, "nan")
    assert Fetcher(timeout=3.0).timeout == 3.0
