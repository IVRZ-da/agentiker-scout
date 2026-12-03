"""R5-03: Der Fix-Prompt landet als Shell-Zeile beim Agenten.

Der Test fuehrt die Zeile wirklich in einer Shell aus — mit einem Dateinamen,
der ein Kommando enthaelt. Ohne Quoting entstuende die Marker-Datei.
"""

import subprocess

from scout.bughunt.bughunt_fix import build_fix_prompt


def _verify_line(prompt: str) -> str:
    for line in prompt.splitlines():
        if "python3 -c" in line:
            return line.strip().strip("`").strip()
    raise AssertionError("keine Verifizierungszeile im Prompt")


class TestFixPromptQuoting:
    def test_dollar_substitution_does_not_execute(self, tmp_path) -> None:
        marker = tmp_path / "PWNED"
        nasty = f"src/a$(touch {marker}).py"
        prompt = build_fix_prompt({"file": nasty, "line": 3, "title": "x"}, None)
        cmd = _verify_line(prompt)
        subprocess.run(["sh", "-c", cmd], cwd=tmp_path, capture_output=True, timeout=30)
        assert not marker.exists(), f"Shell-Substitution ausgefuehrt: {cmd}"

    def test_single_quote_does_not_break_out(self, tmp_path) -> None:
        marker = tmp_path / "PWNED2"
        nasty = f"src/a'; touch {marker}; echo '.py"
        prompt = build_fix_prompt({"file": nasty, "line": 1, "title": "x"}, None)
        cmd = _verify_line(prompt)
        subprocess.run(["sh", "-c", cmd], cwd=tmp_path, capture_output=True, timeout=30)
        assert not marker.exists(), f"Quoting aufgebrochen: {cmd}"

    def test_newline_cannot_split_the_command(self) -> None:
        prompt = build_fix_prompt({"file": "a\nrm -rf /tmp/x.py", "line": 1}, None)
        cmd = _verify_line(prompt)
        assert "\n" not in cmd
        assert cmd.count("python3 -c") == 1

    def test_plain_path_stays_readable(self) -> None:
        prompt = build_fix_prompt({"file": "src/pkg/mod.py", "line": 7}, None)
        cmd = _verify_line(prompt)
        assert "src/pkg/mod.py" in cmd
        assert cmd.startswith("python3 -c ")


class TestFixPromptPathCheck:
    def test_outside_project_is_flagged(self) -> None:
        prompt = build_fix_prompt({"file": "/etc/passwd", "line": 1}, None, project_root="/tmp/proj")
        assert "Pfad-Warnung" in prompt
        assert "/etc/passwd" in prompt

    def test_inside_project_is_not_flagged(self, tmp_path) -> None:
        target = tmp_path / "pkg" / "a.py"
        target.parent.mkdir(parents=True)
        target.write_text("x = 1\n", encoding="utf-8")
        prompt = build_fix_prompt(
            {"file": str(target), "line": 1}, None, project_root=str(tmp_path)
        )
        assert "Pfad-Warnung" not in prompt

    def test_without_project_root_no_warning(self) -> None:
        prompt = build_fix_prompt({"file": "/etc/passwd", "line": 1}, None)
        assert "Pfad-Warnung" not in prompt


class TestFixPromptVerificationRuns:
    """R7-01: Die Verifizierungszeile muss nicht nur sicher, sondern ausfuehrbar sein.

    Der R5-03-Fix quotete die Shell-Ebene, verlor aber die Quotes IM
    Python-Ausdruck (`open(/pfad/x.py)`). Die R5-Tests oben fuehren die Zeile
    aus und pruefen nur, dass nichts ausbricht — nicht, dass sie funktioniert.
    """

    def test_absolute_python_path_compiles(self, tmp_path) -> None:
        target = tmp_path / "mod.py"
        target.write_text("x = 1\n", encoding="utf-8")
        prompt = build_fix_prompt({"file": str(target), "line": 1, "title": "x"}, None)
        proc = subprocess.run([_sh(), "-c", _verify_line(prompt)],
                              capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr

    def test_python_path_with_space_and_quote(self, tmp_path) -> None:
        target = tmp_path / "it's a mod.py"
        target.write_text("x = 1\n", encoding="utf-8")
        prompt = build_fix_prompt({"file": str(target), "line": 1, "title": "x"}, None)
        proc = subprocess.run([_sh(), "-c", _verify_line(prompt)],
                              capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr

    def test_real_repo_file_compiles(self) -> None:
        from pathlib import Path

        target = Path(__file__).resolve().parent.parent / "bughunt" / "bughunt_fix.py"
        prompt = build_fix_prompt({"file": str(target), "line": 1, "title": "x"}, None)
        proc = subprocess.run([_sh(), "-c", _verify_line(prompt)],
                              capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr


class TestFixPromptRelativePath:
    """R7-02: Findings tragen haeufig relative Pfade (Agenten erfassen 'src/x.py')."""

    def test_relative_path_inside_project_is_not_flagged(self, tmp_path) -> None:
        (tmp_path / "pkg").mkdir()
        (tmp_path / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
        prompt = build_fix_prompt({"file": "pkg/a.py", "line": 1}, None,
                                  project_root=str(tmp_path))
        assert "Pfad-Warnung" not in prompt

    def test_relative_escape_is_still_flagged(self, tmp_path) -> None:
        prompt = build_fix_prompt({"file": "../outside.py", "line": 1}, None,
                                  project_root=str(tmp_path / "proj"))
        assert "Pfad-Warnung" in prompt


def _sh() -> str:
    import shutil

    return shutil.which("sh") or "/bin/sh"
