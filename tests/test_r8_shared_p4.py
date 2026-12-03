"""Regressionstests Runde 8 — P4 shared (C-07 bis C-13).

Ein Test je Befund. C-08/C-10/C-09 arbeiten mit echten Hardlinks bzw.
Symlinks (``tmp_path``), damit die Dedupe-/Ausserhalb-Logik nicht nur gegen
einen Mock laeuft.
"""

from __future__ import annotations

import json
import os

from scout.shared import grep_batch, paths, regex_scan, usage


def _pattern(pid: str = "P1", query: str = "HIT", glob: str = "") -> dict:
    pattern = {"pattern_id": pid, "scan_query": query}
    if glob:
        pattern["scan_file_glob"] = glob
    return pattern


# ---------------------------------------------------------------------------
# C-07: uebersprungene Dateien werden im Status gemeldet
# ---------------------------------------------------------------------------


def test_c07_skipped_files_are_reported(tmp_path):
    root = tmp_path / "tree"
    root.mkdir()
    (root / "small.py").write_text("SECRET = 'HIT'\n", encoding="utf-8")
    # > MAX_FILE_BYTES: wird uebersprungen, nicht gescannt.
    (root / "big.py").write_text("x" * (regex_scan.MAX_FILE_BYTES + 1), encoding="utf-8")
    blocked = root / "blocked.py"
    blocked.write_text("SECRET = 'HIT'\n", encoding="utf-8")
    blocked.chmod(0o000)

    status: dict[str, str] = {}
    try:
        results = regex_scan.regex_batch([_pattern(query="SECRET")], str(root),
                                         status=status)
    finally:
        blocked.chmod(0o644)

    # Der Treffer der kleinen Datei bleibt erhalten.
    assert [hit["file"] for hit in results["P1"]].count(str(root / "small.py")) == 1
    # ... aber der Lauf ist nicht vollstaendig: Grund und Anzahl stehen im Status.
    assert status["P1"].startswith("skipped:"), status
    assert "too_large=1" in status["P1"]
    if os.geteuid() != 0:  # root darf chmod-000 lesen
        assert "unreadable=1" in status["P1"]


# ---------------------------------------------------------------------------
# C-08: Hardlink auf dieselbe Inode zaehlt nur einmal
# ---------------------------------------------------------------------------


def test_c08_hardlink_counts_once(tmp_path):
    (tmp_path / "a.py").write_text("HIT\n", encoding="utf-8")
    os.link(tmp_path / "a.py", tmp_path / "b.py")  # echte zweite Inode-Referenz

    results = grep_batch.grep_batch([_pattern()], str(tmp_path))

    assert len(results["P1"]) == 1, results["P1"]


# ---------------------------------------------------------------------------
# C-09: Alias-Pfad bleibt, kanonischer Pfad kommt zusaetzlich mit
# ---------------------------------------------------------------------------


def test_c09_alias_hit_carries_real_path(tmp_path):
    root = tmp_path / "proj"
    (root / "echt").mkdir(parents=True)
    target = root / "echt" / "ziel.py"
    target.write_text("HIT\n", encoding="utf-8")
    os.symlink(target, root / "alias.py")

    results = grep_batch.grep_batch([_pattern(glob="alias.py")], str(root))

    hits = results["P1"]
    assert len(hits) == 1, hits
    # Der Alias ist der nutzbare Ort ...
    assert hits[0]["file"].endswith("alias.py")
    # ... der kanonische Pfad ist zusaetzlich nachvollziehbar.
    assert hits[0]["real_path"] == os.path.realpath(target)


# ---------------------------------------------------------------------------
# C-10: Treffer hinter einem Symlink nach AUSSEN verschwinden nicht still
# ---------------------------------------------------------------------------


def test_c10_outside_symlink_hits_are_counted(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    outside = tmp_path / "aussen"
    outside.mkdir()
    (outside / "secret.py").write_text("HIT\n", encoding="utf-8")
    os.symlink(outside, root / "link")

    status: dict[str, str] = {}
    results = grep_batch.grep_batch([_pattern()], str(root), status=status)

    # Fremdtreffer bleiben verworfen (R7-05) ...
    assert results["P1"] == []
    # ... aber der Aufrufer sieht, dass Treffer verworfen wurden.
    assert status.get("P1") == "skipped_outside:1", status


# ---------------------------------------------------------------------------
# C-11: Usage-Log respektiert HERMES_HOME
# ---------------------------------------------------------------------------


def test_c11_usage_log_follows_hermes_home(tmp_path, monkeypatch):
    home = tmp_path / "fremdes-profil"
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.delenv(usage.LOG_ENV, raising=False)

    assert usage.log_path() == home / "logs" / "plugin-usage.jsonl"

    usage.on_post_tool_call(tool_name="bughunt", args={"op": "scan"})
    written = (home / "logs" / "plugin-usage.jsonl").read_text(encoding="utf-8")
    assert json.loads(written.splitlines()[-1])["op"] == "scan"


# ---------------------------------------------------------------------------
# C-12: relatives HERMES_HOME wird fuer beide Wurzeln aufgeloest
# ---------------------------------------------------------------------------


def test_c12_relative_hermes_home_is_resolved_for_both_roots(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HERMES_HOME", "relhome")
    monkeypatch.delenv(paths.ENV_DATA_DIR, raising=False)

    legacy = paths.legacy_root()
    data = paths.resolve_data_root()

    assert legacy.is_absolute(), legacy
    assert data.is_absolute(), data
    assert legacy == (tmp_path / "relhome" / "data" / "scout")
    assert data == (tmp_path / "relhome" / "plugin-data" / "agentiker-scout")


# ---------------------------------------------------------------------------
# C-13: op wird wie im Dispatcher normalisiert (Kurzname, klein)
# ---------------------------------------------------------------------------


def test_c13_op_is_normalized():
    assert usage._op_of({"args": {"op": "  BUG_HUNT_Scan "}}) == "scan"
    assert usage._op_of({"args": {"op": "research_save"}}) == "save"
    assert usage._op_of({"args": json.dumps({"op": "ANALYSIS_Grep"})}) == "grep"
    assert usage._op_of({"args": {"op": "  "}}) is None
