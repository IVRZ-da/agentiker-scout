"""R14-13: die Command-Injection-Gegenprobe darf sich nicht selbst bestaetigen.

Zwei Ursachen im Befund:
1. ``bug_hunt_scan`` rief ``_verify_command_injection`` nie auf — S023-Treffer
   aus dem Preset-Scan wurden ungeprueft als P0 gespeichert.
2. Die Gegenprobe las rohen Text: ein Kommentar, der ``shell=True`` nur
   beschreibt, hob die Entschaerfung auf.
"""
from __future__ import annotations

from scout.bughunt.bughunt_hooks import _strip_code_comment, _verify_command_injection
from scout.bughunt.tools.scan import _looks_like_command_injection


def _write(tmp_path, body: str):
    p = tmp_path / "mod.py"
    p.write_text(body, encoding="utf-8")
    return str(p)


def test_prose_in_comment_does_not_confirm(tmp_path):
    path = _write(tmp_path, (
        "# Sicherheitsregel: niemals subprocess.run(cmd, shell=True)\n"
        "import subprocess\n"
        "subprocess.run(['grep', 'x'])\n"
    ))
    finding = {"rule": "S023", "file": path, "line": 3}
    assert _verify_command_injection(finding) is False


def test_real_shell_true_is_confirmed(tmp_path):
    path = _write(tmp_path, (
        "import subprocess\n"
        "subprocess.run('grep x | wc -l', shell=True)\n"
    ))
    finding = {"rule": "S023", "file": path, "line": 2}
    assert _verify_command_injection(finding) is True


def test_list_call_without_shell_is_dropped(tmp_path):
    path = _write(tmp_path, (
        "import subprocess\n"
        "subprocess.run(['grep', 'x'])\n"
    ))
    finding = {"rule": "S023", "file": path, "line": 2}
    assert _verify_command_injection(finding) is False


def test_strip_code_comment():
    assert _strip_code_comment("x = 1  # shell=True") == "x = 1  "
    assert _strip_code_comment("y = 2 // shell=True") == "y = 2 "
    assert _strip_code_comment("z = 3") == "z = 3"


def test_scan_path_recognises_command_injection():
    assert _looks_like_command_injection({"pattern_id": "S023"})
    assert _looks_like_command_injection({"title": "P0 Command Injection"})
    assert not _looks_like_command_injection({"pattern_id": "C011", "title": "assert"})
