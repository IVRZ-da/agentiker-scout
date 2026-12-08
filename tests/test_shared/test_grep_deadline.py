"""R14-26: grep_batch hat ein Gesamtbudget statt 60 s pro Aufruf.

Der C8-Kommentar stand ohne Code da: jeder Chunk bekam erneut das volle
Timeout, die Laufzeit war n x 60 s ohne Obergrenze.
"""
from __future__ import annotations

from scout.shared import grep_batch as gb


def test_budget_factor_exists():
    assert gb._TOTAL_BUDGET_FACTOR >= 2


def test_exhausted_budget_marks_timeout(monkeypatch, tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")

    # erster tick = Deadline-Berechnung, zweiter = Restzeit bereits vorbei
    ticks = iter([0.0, 10_000.0])
    monkeypatch.setattr(gb.time, "monotonic", lambda: next(ticks, 10_000.0))

    status: dict[str, str] = {}
    result = gb.grep_batch(
        [{"pattern_id": "T1", "scan_query": "x = 1", "scan_file_glob": "*.py"}],
        str(tmp_path), timeout=1, status=status,
    )

    assert status.get("T1") == "timeout"
    assert not (result or {}).get("T1")


def test_no_deadline_comment_without_code():
    from pathlib import Path

    source = Path(gb.__file__).read_text(encoding="utf-8")
    assert "C8: Deadline fuer den ganzen Lauf." not in source
    assert "_remaining_timeout()" in source


def test_normal_run_still_works(tmp_path):
    (tmp_path / "a.py").write_text("needle = 1\n", encoding="utf-8")
    status: dict[str, str] = {}
    result = gb.grep_batch(
        [{"pattern_id": "T1", "scan_query": "needle", "scan_file_glob": "*.py"}],
        str(tmp_path), timeout=10, status=status,
    )
    assert result["T1"], result
    assert status.get("T1") in (None, "")
