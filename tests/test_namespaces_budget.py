"""R15-15/34: Dispatcher-Grenzen und Schema-Budget.

- `depth` bewarb max=5 (inspect), `architecture` prueft gegen max=3 — ein
  schema-konformer Aufruf wurde abgewiesen (Grenzen waren die des ersten Ops).
  R16-34: architecture kappt nicht mehr still, `depth_requested` steht im Report.
- `_OP_DESC_LIMIT=34`: die Zahl war mit dem 18k-Budget begruendet, obwohl auch
  45 Zeichen gepasst haetten; sie bleibt als Sicherheitsabstand
  (Ist: 17.623 von 18.000 Zeichen, der Test haelt die Summe fest).
"""
from __future__ import annotations

from scout.namespaces import _OP_DESC_LIMIT, _merged_parameters


class _Tool:
    def __init__(self, name: str, desc: str, props: dict, op: str = "op"):
        self.name = name
        self.description = desc
        self.schema = {"parameters": {"type": "object", "properties": props}}
        self.ops = [{"op": op, "description": desc}]


def test_conflicting_bounds_are_not_advertised():
    a = _Tool("analysis_inspect", "inspect",
              {"depth": {"type": "integer", "minimum": 1, "maximum": 5}})
    b = _Tool("analysis_architecture", "architecture",
              {"depth": {"type": "integer", "minimum": 1, "maximum": 3}})

    merged = _merged_parameters([a, b])
    depth = merged.get("properties", merged)["depth"]

    assert "maximum" not in depth, "konfliktare Grenze darf nicht beworben werden"
    assert "je nach op" in depth.get("description", "")


def test_shared_bounds_survive():
    a = _Tool("analysis_a", "a", {"limit": {"type": "integer", "minimum": 1, "maximum": 10}})
    b = _Tool("analysis_b", "b", {"limit": {"type": "integer", "minimum": 1, "maximum": 10}})

    merged = _merged_parameters([a, b])
    limit = merged.get("properties", merged)["limit"]
    assert limit["minimum"] == 1
    assert limit["maximum"] == 10


def test_op_desc_limit_is_38():
    """R15-34: 34 war zu knapp, 45 sprengt das Budget (18.367 Zeichen).

    Der Befund des Subagenten (45 -> 15.288) mass nur einen Teil der
    Serialisierung; mit allow_file und der vollen Dispatcher-Summe sind es
    18.367. 38 haelt das Budget mit Puffer."""
    assert _OP_DESC_LIMIT == 38


def test_schema_budget_stays_under_18000():
    """Das harte Budget fuer alle drei Dispatcher-Schemas (Audit-Skript)."""
    import re
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "tool_schema_audit.py"
    if not script.exists():  # pragma: no cover
        import pytest
        pytest.skip("Audit-Skript fehlt")

    out = subprocess.run([sys.executable, str(script)], capture_output=True,
                         text=True, cwd=str(script.parent.parent)).stdout
    match = re.search(r"([\d.,]+) Zeichen", out)
    assert match, out
    total = int(match.group(1).replace(".", "").replace(",", ""))
    assert total < 18000, f"Schema-Budget ueberschritten: {total}\n{out}"
