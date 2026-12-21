"""R3/R4 (0.6.33): eine gemeinsame Form fuer Teilerfolg, deterministische Pfadpruefung.

R4 — ``shared/grep_batch.py``
    ``partial`` haengt nicht mehr primaer am stderr-**Text** von grep (Format
    und Sprache einer Version), sondern an einer Vorab-Pruefung der
    Eingabepfade: ``os.scandir`` fuer Verzeichnisse, ``os.access(..., R_OK)``
    fuer Dateien. Was dort unlesbar ist, ist eine bekannte Luecke — auch wenn
    grep es nicht meldet. Ein haengender Symlink bleibt statuslos (R7-07).

R3 — ``_fmt.py``
    ``fmt_partial`` ist die eine Huelle: ``status/ok/message`` bleiben (heutige
    Leser brechen nicht), ``reason`` kommt dazu. ``shared/memory.py`` nutzt sie
    fuer den Ausgang der Session-Persistenz.
"""
from __future__ import annotations

import json
import os

import pytest

from scout import _fmt
from scout.shared import grep_batch as grep_batch_module
from scout.shared.grep_batch import grep_batch


def _require_nonroot() -> None:
    """chmod 000 wirkt nur ohne root — root ignoriert Dateirechte."""
    if os.geteuid() == 0:  # pragma: no cover - CI laeuft als normaler User
        pytest.skip("root ignoriert Dateirechte — Fall nicht reproduzierbar")


# ---------------------------------------------------------------------------
# R4: unlesbare Datei -> partial, auch ohne stderr-Beweis
# ---------------------------------------------------------------------------

def test_unreadable_file_is_partial_without_stderr(tmp_path, monkeypatch):
    """grep nennt den Pfad nicht in stderr — der Status darf nicht davon abhaengen.

    Der stderr-Parser ist hier stumm geschaltet (so verhaelt sich eine andere
    grep-Version/Sprache). Die Vorab-Pruefung findet die Luecke trotzdem.
    """
    _require_nonroot()

    (tmp_path / "good.py").write_text("NEEDLE_ALPHA\n", encoding="utf-8")
    locked = tmp_path / "locked.py"
    locked.write_text("NEEDLE_ALPHA\n", encoding="utf-8")
    locked.chmod(0o000)

    # stderr-Parser als Notnagel bewusst blind: "grep: <pfad>: ..." fehlt.
    monkeypatch.setattr(grep_batch_module, "_unreadable_paths", lambda _stderr: [])

    status: dict[str, str] = {}
    try:
        result = grep_batch(
            [{"pattern_id": "P", "scan_query": "NEEDLE_ALPHA", "scan_file_glob": "*.py"}],
            str(tmp_path), status=status)
    finally:
        locked.chmod(0o644)

    # Der lesbare Treffer bleibt gueltig ...
    assert [hit["file"] for hit in result["P"]] == [str(tmp_path / "good.py")]
    # ... und die Luecke ist trotzdem gemeldet.
    assert status.get("P") == "partial", status


def test_unreadable_dir_is_partial_without_stderr(tmp_path, monkeypatch):
    """Unlesbares Verzeichnis: ``os.scandir`` scheitert, Inhalt ist unbekannt."""
    _require_nonroot()

    (tmp_path / "good.py").write_text("NEEDLE_ALPHA\n", encoding="utf-8")
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "hidden.py").write_text("NEEDLE_ALPHA\n", encoding="utf-8")
    locked.chmod(0o000)

    monkeypatch.setattr(grep_batch_module, "_unreadable_paths", lambda _stderr: [])

    status: dict[str, str] = {}
    try:
        result = grep_batch(
            [{"pattern_id": "P", "scan_query": "NEEDLE_ALPHA", "scan_file_glob": "*.py"}],
            str(tmp_path), status=status)
    finally:
        locked.chmod(0o755)

    assert len(result["P"]) == 1
    assert status.get("P") == "partial", status


def test_unreadable_file_outside_glob_is_not_partial(tmp_path, monkeypatch):
    """Vorab-Pruefung ist nicht breiter als der Lauf: ``--include`` filtert vorher."""
    _require_nonroot()

    (tmp_path / "good.py").write_text("NEEDLE_ALPHA\n", encoding="utf-8")
    foreign = tmp_path / "notes.txt"
    foreign.write_text("NEEDLE_ALPHA\n", encoding="utf-8")
    foreign.chmod(0o000)

    monkeypatch.setattr(grep_batch_module, "_unreadable_paths", lambda _stderr: [])

    status: dict[str, str] = {}
    try:
        result = grep_batch(
            [{"pattern_id": "P", "scan_query": "NEEDLE_ALPHA", "scan_file_glob": "*.py"}],
            str(tmp_path), status=status)
    finally:
        foreign.chmod(0o644)

    assert len(result["P"]) == 1
    assert status == {}, status


def test_dangling_symlink_stays_statusless(tmp_path):
    """R7-07 bleibt: ein toter Link ist kein Lesefehler."""
    (tmp_path / "good.py").write_text("NEEDLE_ALPHA\n", encoding="utf-8")
    (tmp_path / "dangling.py").symlink_to(tmp_path / "gibt-es-nicht.py")

    status: dict[str, str] = {}
    result = grep_batch(
        [{"pattern_id": "P", "scan_query": "NEEDLE_ALPHA", "scan_file_glob": "*.py"}],
        str(tmp_path), status=status)

    assert len(result["P"]) == 1
    assert status == {}, status


# ---------------------------------------------------------------------------
# R3: gemeinsame Form
# ---------------------------------------------------------------------------

def test_fmt_partial_keeps_existing_keys_and_adds_reason():
    payload = json.loads(_fmt.fmt_partial("nur teilweise", {"gaps": ["a.py"]}))

    assert payload["status"] == "partial"
    assert payload["ok"] is True
    assert payload["message"] == "nur teilweise"
    assert payload["reason"] == "nur teilweise"
    assert payload["gaps"] == ["a.py"]


def test_memory_persist_outcome_uses_fmt_partial(monkeypatch):
    from scout.shared import memory as mem_mod
    from scout.shared.memory import persist_outcome

    # Mit nur noch einer Domain (bughunt) ist ein Teilerfolg nicht erreichbar;
    # die Form bleibt fuer eine spaetere zweite Domain getestet.
    monkeypatch.setattr(mem_mod, "DOMAINS", ("bughunt", "other"))
    raw = persist_outcome({"bughunt": True, "other": False})
    payload = json.loads(raw)

    assert payload["status"] == "partial"
    assert payload["ok"] is True
    assert payload["reason"] == payload["message"]
    assert payload["written"] == ["bughunt"]
    assert payload["failed"] == ["other"]
    # exakt die gemeinsame Huelle, kein zweites Format
    expected = json.loads(_fmt.fmt_partial(
        payload["message"],
        {"written": ["bughunt"], "failed": ["other"]}))
    assert payload == expected

    # Alle Domains geschrieben -> Erfolg, kein Teilerfolg.
    assert json.loads(persist_outcome({d: True for d in mem_mod.DOMAINS}))[
        "status"] == "ok"
    # Nichts geschrieben (leerer Lauf) -> keine Meldung, kein Teilerfolg.
    assert persist_outcome({}) == ""
