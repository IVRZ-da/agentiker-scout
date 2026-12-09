"""R17-01/R17-02: Regressionen der Fixwellen (Selbstfund Runde 17).

* ``_finding_count`` summierte jede Liste — recommendations/sources zaehlten
  als Funde (``{items: [1,2], recommendations: [a,b,c]}`` -> 5 statt 2)
* der bughunt-Writer liess verwaiste ``.tmp``-Reste liegen (der Shared-Writer
  raeumt sie auf)
"""
from __future__ import annotations

import os
import time

import pytest

from scout.analysis.tools.report import _finding_count
from scout.bughunt.core import patterns as bpat


@pytest.mark.parametrize("findings,expected", [
    ({"items": [1, 2], "recommendations": ["a", "b", "c"]}, 2),
    ({"items": [1], "hotspots": [1, 2], "sources": [1, 2, 3]}, 3),
    ({"items": [1], "recommendations": []}, 1),
    ({"recommendations": ["a", "b"]}, 0),
])
def test_recommendations_are_not_findings(findings, expected):
    assert _finding_count(findings) == expected


def test_writer_sweeps_old_orphans(tmp_path, monkeypatch):
    f = tmp_path / "custom_patterns.json"
    old = tmp_path / f".{f.name}.99999.deadbeef.tmp"
    old.write_text("{}")
    stale = time.time() - 7200
    os.utime(old, (stale, stale))
    bpat._atomic_write_json(f, [{"pattern_id": "CUSTOM_001"}])
    assert not old.exists(), "verwaiste Temp-Datei muss beim Schreiben verschwinden"


def test_writer_keeps_fresh_tmp(tmp_path):
    f = tmp_path / "custom_patterns.json"
    fresh = tmp_path / f".{f.name}.99999.deadbeef.tmp"
    fresh.write_text("{}")
    bpat._atomic_write_json(f, [{"pattern_id": "CUSTOM_001"}])
    assert fresh.exists(), "eine frische Temp-Datei kann einem laufenden Schreiber gehoeren"
