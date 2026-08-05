import httpx

from safecode_harness.llm.openai_compat import OpenAICompatLLM
from safecode_harness.llm.port import ToolCall, ToolSpec


def test_parses_tool_call_from_chat_completions():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "Authorization" in request.headers
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "read_file",
                                        "arguments": '{"path": "a.py"}',
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    llm = OpenAICompatLLM(
        base_url="https://example.test/v1",
        api_key="sk-test",
        model="gpt-4o-mini",
        client=client,
    )
    result = llm.complete([], [ToolSpec("read_file", "read", {"type": "object"})])
    assert isinstance(result, ToolCall)
    assert result.action.tool == "read_file"
    assert result.action.args["path"] == "a.py"
