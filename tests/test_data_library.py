"""R5-01: Die YAML-Bibliothek unter data/ gehoert ins Repo.

Ohne sie faellt die Suite auf 47 failed/105 errors und die Framework-
Detection verliert 695 von 734 Detektoren — ohne Fehlermeldung, nur mit
einer Log-Warnung. Diese Tests halten den Zustand fest.
"""

from pathlib import Path

import pytest

PLUGIN_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = PLUGIN_DIR / "data"
PATTERNS_DIR = DATA_DIR / "patterns"
RULES_DIR = DATA_DIR / "rules"


def _yamls(root: Path) -> list[Path]:
    return sorted(root.rglob("*.yaml"))


class TestDataLibrary:
    def test_data_dir_is_in_repo(self) -> None:
        assert DATA_DIR.is_dir(), "data/ fehlt — R5-01 ist zurueck"
        assert PATTERNS_DIR.is_dir()
        assert RULES_DIR.is_dir()

    def test_pattern_files_present(self) -> None:
        files = _yamls(PATTERNS_DIR)
        assert len(files) >= 6, f"nur {len(files)} Pattern-Dateien gefunden"
        names = {f.name for f in files}
        for expected in ("top100.yaml", "owasp.yaml", "medusa.yaml", "nextjs.yaml"):
            assert expected in names, f"{expected} fehlt in data/patterns/"

    def test_rule_files_present(self) -> None:
        files = _yamls(RULES_DIR)
        assert len(files) >= 9, f"nur {len(files)} Rule-Dateien gefunden"

    @pytest.mark.parametrize("root", [PATTERNS_DIR, RULES_DIR])
    def test_files_are_not_empty(self, root: Path) -> None:
        empty = [str(f.relative_to(PLUGIN_DIR)) for f in _yamls(root) if f.stat().st_size == 0]
        assert not empty, f"leere YAML-Dateien: {empty}"

    def test_framework_detector_uses_yaml_rules(self) -> None:
        """Ohne data/rules bleiben nur die 39 Python-Detektoren uebrig."""
        from scout.shared.detectors import FrameworkDetector

        detector = FrameworkDetector(str(PLUGIN_DIR), use_yaml_rules=True)
        assert len(detector._detectors) > 100, (
            f"nur {len(detector._detectors)} Detektoren — data/rules wird nicht geladen"
        )
