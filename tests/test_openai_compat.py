import httpx
import pytest

from safecode_harness.llm.openai_compat import OpenAICompatLLM, parse_pseudo_tool_call
from safecode_harness.llm.port import FinalText, ToolCall, ToolSpec
from safecode_harness.models import Action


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


def test_usage_parsed_into_results():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 4,
                    "total_tokens": 14,
                },
                "choices": [
                    {"message": {"role": "assistant", "content": "hello"}}
                ],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    llm = OpenAICompatLLM(
        base_url="https://example.test/v1",
        api_key="sk-test",
        model="deepseek-v4-flash",
        client=client,
    )
    result = llm.complete([], [])
    assert isinstance(result, FinalText)
    assert result.usage == {
        "prompt_tokens": 10,
        "completion_tokens": 4,
        "total_tokens": 14,
    }


def test_parse_pseudo_tool_call_from_plain_text():
    recovered = parse_pseudo_tool_call(
        "tool_call run_shell {'command': 'python -c \"print(1)\"'}"
    )
    assert recovered is not None
    assert recovered.action.tool == "run_shell"
    assert "python" in recovered.action.args["command"]


def test_plain_text_tool_call_content_becomes_tool_call():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "tool_call list_dir {'path': '.'}",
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
        model="deepseek-v4-flash",
        client=client,
    )
    result = llm.complete([], [ToolSpec("list_dir", "list", {"type": "object"})])
    assert isinstance(result, ToolCall)
    assert result.action.tool == "list_dir"
    assert result.action.args["path"] == "."


def test_timeout_becomes_readable_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    llm = OpenAICompatLLM(
        base_url="https://example.test/v1",
        api_key="sk-test",
        model="deepseek-v4-flash",
        client=client,
        timeout_sec=12,
        max_retries=0,
    )
    with pytest.raises(RuntimeError) as ei:
        llm.complete([], [])
    assert "超时" in str(ei.value)
    assert "deepseek-v4-flash" in str(ei.value)
    assert "timeout=12s" in str(ei.value)


def test_429_becomes_readable_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "rate limit"}})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    llm = OpenAICompatLLM(
        base_url="https://example.test/v1",
        api_key="sk-test",
        model="deepseek-v4-flash",
        client=client,
        max_retries=0,
    )
    with pytest.raises(RuntimeError) as ei:
        llm.complete([], [])
    assert "429" in str(ei.value)
    assert "限流" in str(ei.value)
