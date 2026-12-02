"""R1-A1: save_session muss atomar schreiben.

Vorher: ``path.write_text`` direkt auf die Zieldatei. Ein Abbruch mitten im
Write (ENOSPC, Kill) hinterliess eine halbe JSON-Datei und damit den Verlust
aller Findings der Session. ``_atomic_write_json`` lag ungenutzt daneben.
"""

import json
import os
import threading

import pytest


def _session(bh, sid: str = "atomic"):
    s = bh.BugHuntSession(project="/p")
    s.session_id = sid
    return s


def test_failed_replace_leaves_old_file_intact(bh, monkeypatch):
    """Wenn der letzte Schritt scheitert, bleibt die alte Datei vollstaendig."""
    s = _session(bh)
    bh.save_session(s)
    path = bh.SESSIONS_DIR / "atomic.json"
    before = path.read_text()

    s.add_finding(bh.Finding(title="neu", file="a.py", line=1))

    def boom(src, dst):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        bh.save_session(s)
    monkeypatch.undo()

    assert path.read_text() == before
    assert json.loads(path.read_text())["findings"] == []


def test_no_temp_file_left_after_success(bh):
    s = _session(bh, "clean")
    bh.save_session(s)
    leftovers = [p.name for p in bh.SESSIONS_DIR.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_temp_file_removed_after_failure(bh, monkeypatch):
    s = _session(bh, "failtmp")
    bh.save_session(s)

    def boom(src, dst):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        bh.save_session(s)
    monkeypatch.undo()

    leftovers = [p.name for p in bh.SESSIONS_DIR.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_written_file_is_valid_json(bh):
    s = _session(bh, "valid")
    s.add_finding(bh.Finding(title="x", file="a.py", line=2))
    bh.save_session(s)
    data = json.loads((bh.SESSIONS_DIR / "valid.json").read_text(encoding="utf-8"))
    assert data["session_id"] == "valid"
    assert len(data["findings"]) == 1


def test_unreadable_old_file_is_replaced_not_fatal(bh):
    """Eine kaputte Altdatei (aus der Zeit vor dem Fix) darf das Speichern nicht blockieren."""
    s = _session(bh, "broken")
    (bh.SESSIONS_DIR / "broken.json").write_text('{"findings": [', encoding="utf-8")
    bh.save_session(s)
    data = json.loads((bh.SESSIONS_DIR / "broken.json").read_text(encoding="utf-8"))
    assert data["session_id"] == "broken"


def test_lock_is_released_after_failed_save(bh, monkeypatch):
    """Nach einer Exception im with-Block muss der Lock wieder frei sein."""
    s = _session(bh, "relock")
    bh.save_session(s)

    def boom(src, dst):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        bh.save_session(s)
    monkeypatch.undo()

    done: list[bool] = []
    t = threading.Thread(target=lambda: (bh.save_session(s), done.append(True)))
    t.start()
    t.join(timeout=5)
    assert done == [True], "Lock blieb nach fehlgeschlagenem Save haengen"
