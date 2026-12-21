"""R5-05/14/33/34/35: Hooks, Start-Kontext und Pattern-Accessoren."""

import json
import subprocess
import sys
from pathlib import Path

from scout.bughunt import bughunt_hooks, bughunt_patterns

PLUGIN_ROOT = Path(__file__).resolve().parents[1]


class TestDispatcherRecognition:
    """R5-05: research wurde nicht aufgeloest; code_review.security_scan -> Auto-Findings."""

    def test_code_review_security_scan_maps_to_internal_token(self) -> None:
        assert (
            bughunt_hooks._dispatcher_tool_name("code_review", {"op": "security_scan"})
            == "analysis_security"
        )

    def test_code_review_other_op_passes_through(self) -> None:
        assert bughunt_hooks._dispatcher_tool_name("code_review", {"op": "duplicates"}) == "code_review"

    def test_research_dispatcher_maps_to_legacy_name(self) -> None:
        assert (
            bughunt_hooks._dispatcher_tool_name("research", {"op": "save"})
            == "research_save"
        )

    def test_bughunt_still_maps(self) -> None:
        assert bughunt_hooks._dispatcher_tool_name("bughunt", {"op": "scan"}) == "bug_hunt_scan"

    def test_unknown_tool_passes_through(self) -> None:
        assert bughunt_hooks._dispatcher_tool_name("read_file", {"op": "x"}) == "read_file"

    def test_missing_op_passes_through(self) -> None:
        assert bughunt_hooks._dispatcher_tool_name("analysis", {}) == "analysis"


class TestErrorDetection:
    """R5-35: das Wort 'error' im Rohtext galt als Fehler."""

    def test_ok_result_with_error_field_name_is_not_an_error(self) -> None:
        payload = json.dumps({"status": "ok", "findings": [{"category": "error_handling"}]})
        assert bughunt_hooks._is_error_result(payload) is False

    def test_status_error_is_an_error(self) -> None:
        assert bughunt_hooks._is_error_result(json.dumps({"status": "error"})) is True

    def test_error_field_is_an_error(self) -> None:
        assert bughunt_hooks._is_error_result(json.dumps({"error": "kaputt"})) is True

    def test_plain_text_is_not_treated_as_error(self) -> None:
        assert bughunt_hooks._is_error_result("irgendein Text mit error darin") is False

    def test_empty_result(self) -> None:
        assert bughunt_hooks._is_error_result("") is False


class TestProjectMatch:
    """R5-14: Auto-Findings landeten in der Session eines fremden Projekts."""

    def test_same_root(self, tmp_path) -> None:
        assert bughunt_hooks._same_project(str(tmp_path), str(tmp_path)) is True

    def test_child_path(self, tmp_path) -> None:
        child = tmp_path / "pkg"
        child.mkdir()
        assert bughunt_hooks._same_project(str(tmp_path), str(child)) is True

    def test_foreign_project(self, tmp_path) -> None:
        other = tmp_path / "b"
        other.mkdir()
        assert bughunt_hooks._same_project(str(tmp_path / "a"), str(other)) is False

    def test_missing_values_are_permissive(self) -> None:
        assert bughunt_hooks._same_project("", "/tmp/x") is True


class TestSessionContextCounts:
    """R5-33: abgeschlossene Findings zaehlten als offen."""

    def test_context_reports_only_open_findings(self, monkeypatch) -> None:
        class FakeSession:
            session_id = "s1"
            project = "/proj"
            status = "open"
            findings = [
                {"severity": "P0", "status": "false_positive"},
                {"severity": "P2", "status": "open"},
            ]

            def findings_count(self, only_open: bool = False) -> dict:
                if only_open:
                    return {"P0": 0, "P1": 0, "P2": 1, "P3": 0}
                return {"P0": 1, "P1": 0, "P2": 1, "P3": 0}

        class FakeTracker:
            active_session_id = "s1"

            def is_active(self) -> bool:
                return True

            def summary(self) -> dict:
                return {"session_id": "s1", "tools_used": 1, "files_touched": 1}

        monkeypatch.setattr(bughunt_hooks, "_get_cached", lambda key: None)
        monkeypatch.setattr(bughunt_hooks, "_set_cached", lambda key, value: None)
        core = __import__("scout.bughunt.bughunt_core", fromlist=["x"])
        monkeypatch.setattr(core, "get_tracker", lambda: FakeTracker())
        monkeypatch.setattr(core, "load_session", lambda sid: FakeSession())
        monkeypatch.setattr(
            core, "list_sessions",
            lambda *a, **k: [{"session_id": "s1", "status": "open"}],
        )

        text = bughunt_hooks.session_context()
        assert "1 offen" in text
        assert "P0=1" not in text


class TestPatternAccessors:
    """R5-34: nur resolve_preset lud die Daten."""

    def test_fresh_process_populates_all_accessors(self) -> None:
        code = (
            "import sys;"
            f"sys.path.insert(0, {str(PLUGIN_ROOT.parent)!r});"
            "from scout.bughunt import bughunt_patterns as p;"
            "print(len(p.list_categories()), len(p.list_presets()), "
            "p.get_pattern('A001') is not None, len(p.list_all_patterns()))"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(PLUGIN_ROOT),
        )
        assert result.returncode == 0, result.stderr
        cats, presets, has_a001, all_patterns = result.stdout.split()
        assert int(cats) > 0, f"list_categories leer: {result.stdout}"
        assert int(presets) > 0, f"list_presets leer: {result.stdout}"
        assert has_a001 == "True", f"get_pattern('A001') None: {result.stdout}"
        assert int(all_patterns) > 0

    def test_resolve_preset_still_works(self) -> None:
        assert bughunt_patterns.resolve_preset("all")
