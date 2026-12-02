"""Findings-Aggregation und Session-Zustand in ``analysis_core``.

Zwei Pfade, die bisher nie liefen:

* ``_aggregate_findings`` für ``code_cycle_detector`` — Zyklen landen als
  Zähler plus Detail-Liste (max. 5) in der Session.

Die globale ``_analysis_session`` wird nach jedem Test zurückgesetzt. Die
Persistenz liegt seit 0.6.18 ausschliesslich in ``scout.shared.memory``
(``on_session_finalize``); ``persist_analysis_session`` gibt es nicht mehr.
"""

from __future__ import annotations

import json

import pytest

from scout.analysis import analysis_core as core


@pytest.fixture(autouse=True)
def clean_session():
    core._analysis_session.reset()
    yield
    core._analysis_session.reset()


class TestAggregateCycles:
    def test_cycles_are_counted_and_details_capped(self):
        core._analysis_session.start("architecture", "Zyklus-Analyse")

        cycles = [{"chain": f"mod{i} -> mod{i + 1}"} for i in range(7)]
        core._aggregate_findings(
            "code_cycle_detector", {"path": "/projekt"}, json.dumps({"cycles": cycles})
        )

        assert core._analysis_session.findings["cycles"] == 7
        assert len(core._analysis_session.findings["cycle_details"]) == 5

    def test_no_cycles_leaves_findings_untouched(self):
        core._analysis_session.start("architecture", "Zyklus-Analyse")

        core._aggregate_findings("code_cycle_detector", {}, {"cycles": []})

        assert "cycles" not in core._analysis_session.findings
