"""Tool calls written as text by local models are run, not shown to the user."""

from __future__ import annotations

import json

from openjarvis.agents.text_tool_calls import extract_text_tool_calls

TOOLS = ["file_write", "web_search"]


def test_use_mcp_tool_block_becomes_a_call():
    text = (
        "Voici le script.\n<use_mcp_tool> <server>OpenJarvis-Travail</server> "
        "<tool>file_write</tool> <arguments> "
        '{"path": "a.py", "content": "print(\\"ok\\")\\n"} '
        "</arguments> </use_mcp_tool>"
    )
    found = extract_text_tool_calls(text, TOOLS)
    assert [c["name"] for c in found.calls] == ["file_write"]
    assert json.loads(found.calls[0]["arguments"]) == {
        "path": "a.py",
        "content": 'print("ok")\n',
    }
    assert found.content == "Voici le script."


def test_qwen_tool_call_block_becomes_a_call():
    text = '<tool_call>{"name": "web_search", "arguments": {"query": "ps4"}}</tool_call>'
    found = extract_text_tool_calls(text, TOOLS)
    assert json.loads(found.calls[0]["arguments"]) == {"query": "ps4"}
    assert found.content == ""


def test_unrecoverably_malformed_json_for_known_tool_is_reported_broken():
    # Bad escaping is repaired now, but a structural break (here a missing value)
    # cannot be, so the call is still reported broken rather than run blindly.
    text = (
        "<use_mcp_tool><tool>file_write</tool><arguments>"
        '{"path": "ftp.py", "content": }'
        "</arguments></use_mcp_tool>"
    )
    found = extract_text_tool_calls(text, TOOLS)
    assert found.calls == []
    assert found.broken == ["file_write"]


def test_unescaped_windows_path_backslashes_are_recovered():
    # A local model routinely emits a raw Windows path, so the JSON has lone
    # backslashes (\U, \c, \D...) that strict json.loads rejects. The call must
    # still run rather than be shown to the user or looped as broken.
    text = (
        "<use_mcp_tool><server>OpenJarvis-Travail</server><tool>file_write</tool>"
        '<arguments>{"path": "C:\\Users\\casim\\Documents\\projet.py", '
        '"content": "ok"}</arguments></use_mcp_tool>'
    )
    found = extract_text_tool_calls(text, TOOLS)
    assert found.broken == []
    assert [c["name"] for c in found.calls] == ["file_write"]
    assert json.loads(found.calls[0]["arguments"]) == {
        "path": r"C:\Users\casim\Documents\projet.py",
        "content": "ok",
    }


def test_valid_json_escapes_survive_the_backslash_repair():
    # The repair must not corrupt legitimately escaped backslashes/newlines.
    text = (
        "<use_mcp_tool><tool>file_write</tool><arguments>"
        '{"path": "C:\\\\Users\\\\a.txt", "content": "line1\\nline2"}'
        "</arguments></use_mcp_tool>"
    )
    found = extract_text_tool_calls(text, TOOLS)
    assert json.loads(found.calls[0]["arguments"]) == {
        "path": r"C:\Users\a.txt",
        "content": "line1\nline2",
    }


def test_unescaped_quotes_and_newlines_in_content_are_recovered():
    # A local model writing code into file_write leaves quotes and newlines raw.
    # The repair must escape them without mistaking a ``":"`` inside the code for
    # the end of the value.
    text = (
        "<use_mcp_tool><tool>file_write</tool><arguments>"
        '{"path": "a.py", "content": "if __name__ == "__main__":\n'
        '    print("hi")\n"}'
        "</arguments></use_mcp_tool>"
    )
    found = extract_text_tool_calls(text, TOOLS)
    assert found.broken == []
    assert json.loads(found.calls[0]["arguments"]) == {
        "path": "a.py",
        "content": 'if __name__ == "__main__":\n    print("hi")\n',
    }


def test_unescaped_quotes_around_a_shell_arg_are_recovered():
    text = (
        "<use_mcp_tool><tool>file_write</tool><arguments>"
        '{"path": "p", "content": "code "C:\\Users\\me""}'
        "</arguments></use_mcp_tool>"
    )
    found = extract_text_tool_calls(text, TOOLS)
    assert found.broken == []
    assert json.loads(found.calls[0]["arguments"])["content"] == r'code "C:\Users\me"'


def test_unknown_tools_and_plain_text_are_left_alone():
    text = "<tool_call>{\"name\": \"rm_everything\", \"arguments\": {}}</tool_call> et <b>gras</b>"
    found = extract_text_tool_calls(text, TOOLS)
    assert found.calls == [] and found.broken == []
    assert found.content == text


def test_orchestrator_runs_text_tool_call():
    from openjarvis.agents.orchestrator import OrchestratorAgent
    from openjarvis.core.types import ToolResult
    from openjarvis.tools._stubs import BaseTool, ToolSpec

    ran = []

    class Echo(BaseTool):
        tool_id = "echo"

        @property
        def spec(self):
            return ToolSpec(
                name="echo",
                description="echo",
                parameters={"type": "object", "properties": {"x": {"type": "string"}}},
            )

        def execute(self, **params):
            ran.append(params)
            return ToolResult(tool_name="echo", content="fait", success=True)

    replies = iter([
        {"content": '<tool_call>{"name": "echo", "arguments": {"x": "1"}}</tool_call>'},
        {"content": "Terminé."},
    ])

    class Engine:
        engine_id = "fake"

        def generate(self, messages, **kw):
            return next(replies)

        def health(self):
            return True

    agent = OrchestratorAgent(Engine(), "m", tools=[Echo()])
    result = agent.run("vas-y")
    assert ran == [{"x": "1"}]
    assert result.content == "Terminé."


def test_orchestrator_asks_model_to_redo_a_broken_text_call():
    from openjarvis.agents.orchestrator import OrchestratorAgent
    from openjarvis.core.types import ToolResult
    from openjarvis.tools._stubs import BaseTool, ToolSpec

    seen = []

    class Write(BaseTool):
        tool_id = "file_write"

        @property
        def spec(self):
            return ToolSpec(name="file_write", description="w", parameters={"type": "object"})

        def execute(self, **params):
            return ToolResult(tool_name="file_write", content="écrit", success=True)

    replies = iter([
        # Structurally broken (missing value) -> cannot be repaired, so the
        # orchestrator must ask the model to redo it rather than run it.
        {"content": '<tool_call>{"name": "file_write", "arguments": {"path": }}</tool_call>'},
        {"content": "", "tool_calls": [
            {"id": "c1", "name": "file_write", "arguments": '{"path": "a.py", "content": "x"}'}
        ]},
        {"content": "Fichier créé."},
    ])

    class Engine:
        engine_id = "fake"

        def generate(self, messages, **kw):
            seen.append([m.content for m in messages])
            return next(replies)

        def health(self):
            return True

    result = OrchestratorAgent(Engine(), "m", tools=[Write()]).run("écris")
    assert result.content == "Fichier créé."
    assert any("not valid JSON" in (c or "") for c in seen[1])
