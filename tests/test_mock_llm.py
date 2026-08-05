from safecode_harness.models import Action
from safecode_harness.llm.port import FinalText, ToolCall
from safecode_harness.llm.mock import MockLLM


def test_mock_returns_scripted_actions():
    script = [
        ToolCall(Action(id="1", tool="read_file", args={"path": "a.py"})),
        FinalText("done"),
    ]
    llm = MockLLM(script)
    r1 = llm.complete([], [])
    r2 = llm.complete([], [])
    assert isinstance(r1, ToolCall) and r1.action.tool == "read_file"
    assert isinstance(r2, FinalText) and r2.content == "done"
