"""Scout-System-Prompt-Sektion (Task A der Konsolidierung).

Die Sektion ist die einzige Stelle, an der Scout Text in den System-Prompt legt;
sie laeuft ueber ``ctx.register_system_prompt_section`` (oeffentliche API,
Hermes friert den Text beim Session-Start ein). Inhalt bewusst minimal: nur der
bughunt-Dispatcher, weil analysis/research die Konsolidierung nicht ueberleben
und die Sektion mit bughunt nach code_intel wandert.
"""

from __future__ import annotations

import re

import scout

ID_RE = re.compile(r"^[a-z0-9._-]{1,128}$")


def _ctx_with_section():
    from tests.fakes import MockPluginContext

    return MockPluginContext()


def test_register_registers_section(monkeypatch):
    ctx = _ctx_with_section()
    monkeypatch.setattr("scout._register_tools", lambda c: None)
    monkeypatch.setattr("scout._register_hooks", lambda c: None)
    monkeypatch.setattr("scout._ensure_dirs", lambda: None)

    scout.register(ctx)

    ctx.register_system_prompt_section.assert_called_once()
    args, kwargs = ctx.register_system_prompt_section.call_args
    assert args[0] == scout._STEERING_SECTION_ID
    assert isinstance(args[1], str)


def test_section_id_is_valid():
    assert ID_RE.match(scout._STEERING_SECTION_ID)


def test_section_text_is_minimal_and_names_bughunt():
    text = scout._STEERING_TEXT
    assert len(text) <= 4000, "Hermes-Deckel ist 4000 Zeichen"
    assert "bughunt" in text
    assert "tool_call(" in text
    assert "op=start" in text or "start|finding" in text
    # analysis/research gehen in der Abgabe — sie duerfen nicht als Zusage im
    # Text stehen.
    assert "analysis_" not in text
    assert "research_" not in text


def test_missing_hermes_api_does_not_break_register(monkeypatch):
    class OldCtx:
        def register_tool(self, *a, **k):
            pass

        def register_hook(self, *a, **k):
            pass

    monkeypatch.setattr("scout._register_tools", lambda c: None)
    monkeypatch.setattr("scout._register_hooks", lambda c: None)
    monkeypatch.setattr("scout._ensure_dirs", lambda: None)

    scout.register(OldCtx())  # darf nicht werfen
    assert True


def test_section_function_swallows_errors():
    class BrokenCtx:
        def register_system_prompt_section(self, *a, **k):
            raise RuntimeError("aeltere Hermes-Version")

    scout._register_steering_section(BrokenCtx())  # kein Fehler nach aussen
