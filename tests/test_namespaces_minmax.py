"""R14-29: der Dispatcher setzt minimum/maximum/minLength durch."""
from __future__ import annotations

import pytest

from scout.namespaces import _range_errors


@pytest.mark.parametrize("value,spec,expected", [
    (0, {"minimum": 1}, True),
    (1, {"minimum": 1}, False),
    (99, {"maximum": 10}, True),
    (10, {"maximum": 10}, False),
    (5, {"minimum": 1, "maximum": 10}, False),
    ("ab", {"minLength": 3}, True),
    ("abc", {"minLength": 3}, False),
    ("abcd", {"maxLength": 3}, True),
])
def test_range_errors(value, spec, expected):
    assert bool(_range_errors("x", value, spec)) is expected


def test_bool_is_not_treated_as_number():
    """``True`` ist in Python ein int — die Grenzpruefung darf es nicht klemmen."""
    assert _range_errors("flag", True, {"minimum": 5}) == []


def test_merged_schema_keeps_bounds():
    """R14-29: Grenzen wurden beim Zusammenfuehren verworfen und nie beworben."""
    from scout.namespaces import _merged_parameters

    class FakeTool:
        schema = {
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
            }
        }

    merged = _merged_parameters([FakeTool()])
    props = merged.get("properties", merged)
    assert props["limit"]["minimum"] == 1
    assert props["limit"]["maximum"] == 50
