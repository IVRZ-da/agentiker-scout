"""R14-10 + R14-25: Store-Ausfall muss sichtbar sein, tote Re-Exports nicht.

R14-10: Ein kaputter Pattern-Store lief als "0 Patterns gescannt, status ok"
weiter — Ausfall und "nichts gefunden" waren nicht unterscheidbar.
R14-25: `CPP_DETECTOR`/`JAVA_DETECTOR`/`RUBY_DETECTOR` waren tote Importe in
der Fassade (nicht in `__all__`, kein Konsument).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scout.analysis.tools import arch_deadcode
from scout.analysis.tools.base import _run_shared_pattern_scans
from scout.shared import framework_detector as fd
from scout.shared import patterns as pm


@pytest.fixture
def corrupt_store(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "PATTERNS_DIR", tmp_path)
    monkeypatch.setattr(pm, "SHARED_PATTERNS_FILE", tmp_path / "shared_patterns.json")
    monkeypatch.setattr(pm, "PATTERNS_CORE_MIGRATED", tmp_path / ".scout_migrated")
    store = tmp_path / "shared_patterns.json"
    store.write_text("{kaputt", encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "a.py").write_text("x = 1\n", encoding="utf-8")
    return store, proj


def test_corrupt_store_sets_status_signal(corrupt_store):
    _store, proj = corrupt_store
    result = _run_shared_pattern_scans(str(proj))

    assert result["incomplete"] is True
    assert result["scan_status"]["__pattern_store__"] == "corrupt"
    assert result["pattern_store_error"]
    assert result["patterns_scanned"] == 0
    assert result["pattern_matches"] == []


def test_deadcode_reports_partial_on_store_failure(corrupt_store):
    _store, proj = corrupt_store
    out = json.loads(arch_deadcode.analysis_deadcode_tool({
        "path": str(proj),
        "persist": False,
        "kinds": ["code-quality"],
    }))

    assert out["status"] == "partial", out.get("status")
    assert out["summary"]["pattern_store_error"]
    assert out["summary"]["patterns_scanned"] == 0
    assert out["summary"]["degraded"] is True


def test_healthy_store_stays_ok(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "PATTERNS_DIR", tmp_path)
    monkeypatch.setattr(pm, "SHARED_PATTERNS_FILE", tmp_path / "shared_patterns.json")
    pm.save_pattern({"name": "print", "scan_query": "print\\(", "scan_file_glob": "**/*.py"})
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "a.py").write_text("print(1)\n", encoding="utf-8")

    result = _run_shared_pattern_scans(str(proj))
    assert result.get("incomplete", False) is False
    assert "pattern_store_error" not in result
    assert result["patterns_scanned"] == 1


def test_framework_facade_has_no_dead_detector_imports():
    source = Path(fd.__file__).read_text(encoding="utf-8")
    for dead in ("CPP_DETECTOR", "JAVA_DETECTOR", "RUBY_DETECTOR"):
        assert dead not in source, f"{dead} ist noch in der Fassade importiert"
