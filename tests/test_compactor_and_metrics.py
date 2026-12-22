import asyncio
import json
from pathlib import Path

from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail, GuardRules
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.llm.mock import MockLLM
from safecode_harness.llm.port import FinalText, Message, ToolCall
from safecode_harness.loop import AgentLoop
from safecode_harness.memory.context_compactor import compact_messages
from safecode_harness.models import Action
from safecode_harness.observability import RunMetrics, estimate_tokens
from safecode_harness.tools.router import ToolRouter


def _long_tool_content(round_idx: int, repeat: int = 60) -> str:
    lines = [f"first-line-{round_idx}"]
    for line in range(repeat):
        lines.append(
            f"2026-08-13 INFO step={line} payload=abcdefghijklmnopqrstuvwxyz0123456789"
        )
    lines.append(f"last-line-{round_idx}")
    return "\n".join(lines)


def _make_conversation(rounds: int = 8) -> list[Message]:
    messages: list[Message] = [
        Message(role="system", content="You are SafeCode."),
        Message(role="user", content="inspect the project"),
    ]
    for i in range(rounds):
        call_id = f"call_{i}"
        messages.append(
            Message(
                role="assistant",
                content="",
                tool_calls=[
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": "run_shell",
                            "arguments": json.dumps({"command": f"echo {i}"}),
                        },
                    }
                ],
            )
        )
        messages.append(
            Message(
                role="tool",
                content=_long_tool_content(i),
                tool_call_id=call_id,
            )
        )
    return messages


def test_compaction_preserves_tool_call_pairing():
    messages = _make_conversation(rounds=6)
    original_contents = [m.content for m in messages]

    compacted, stats = compact_messages(
        messages,
        keep_recent_turns=2,
        max_tool_chars=200,
        token_budget=100,
    )

    assert len(compacted) == len(messages)
    assert stats["compressed_messages"] > 0

    assistant_ids = [
        tc["id"]
        for m in compacted
        if m.role == "assistant" and m.tool_calls
        for tc in m.tool_calls
    ]
    tool_ids = [m.tool_call_id for m in compacted if m.role == "tool" and m.tool_call_id]
    assert assistant_ids == [f"call_{i}" for i in range(6)]
    assert tool_ids == assistant_ids
    assert all(m.role in {"system", "user", "assistant", "tool"} for m in compacted)
    assert compacted[0].role == "system" and compacted[1].role == "user"

    # Original audit trail must not be mutated.
    assert [m.content for m in messages] == original_contents


def test_compaction_trims_old_tools_and_keeps_recent():
    messages = _make_conversation(rounds=8)
    tool_messages = [m for m in messages if m.role == "tool"]

    compacted, stats = compact_messages(
        messages,
        keep_recent_turns=4,
        max_tool_chars=400,
        token_budget=500,
    )

    assert stats["tokens_before"] > 500
    assert stats["tokens_saved"] > 0
    assert stats["tokens_after"] < stats["tokens_before"]
    assert stats["compressed_messages"] == 4

    compacted_tools = [m for m in compacted if m.role == "tool"]
    assert len(compacted_tools) == len(tool_messages)
    for old, new in zip(tool_messages[:4], compacted_tools[:4]):
        assert "[compacted from" in new.content
        assert len(new.content) <= 400
        assert old.content.startswith(new.content.splitlines()[0])
        assert old.content != new.content
    for original, kept in zip(tool_messages[4:], compacted_tools[4:]):
        assert kept.content == original.content


def test_compaction_noop_under_budget():
    messages = _make_conversation(rounds=3)
    compacted, stats = compact_messages(messages, token_budget=10_000_000)
    assert stats["compressed_messages"] == 0
    assert stats["tokens_saved"] == 0
    assert stats["tokens_before"] == stats["tokens_after"]
    assert [m.content for m in compacted] == [m.content for m in messages]


def _make_loop(tmp_path: Path, llm) -> AgentLoop:
    return AgentLoop(
        workspace=tmp_path,
        llm=llm,
        tools=ToolRouter(tmp_path),
        fence=WorkspaceFence(tmp_path),
        guardrail=Guardrail(GuardRules(deny_patterns=[r"rm\s+-rf\s+/"], ask_patterns=[r"rm\s+-rf"])),
        hitl=HITLStateMachine(timeout_sec=0.1),
        max_steps=5,
    )


def test_agent_loop_done_event_includes_metrics(tmp_path: Path):
    llm = MockLLM(
        [
            ToolCall(Action("a1", "list_dir", {"path": "."})),
            FinalText("done"),
        ]
    )
    loop = _make_loop(tmp_path, llm)
    asyncio.run(loop.run("list files"))

    done_events = [e for e in loop.events if e.type == "done"]
    assert done_events
    metrics = done_events[-1].payload["metrics"]
    expected_keys = set(RunMetrics.__dataclass_fields__.keys())
    assert expected_keys.issubset(metrics.keys())
    assert metrics["steps"] == 2
    assert metrics["prompt_tokens"] > 0
    assert metrics["completion_tokens"] > 0
    assert metrics["total_tokens"] == (
        metrics["prompt_tokens"] + metrics["completion_tokens"]
    )
    assert metrics["llm_latency_ms"] >= 0
    assert metrics["tool_latency_ms"] >= 0
    assert metrics["guardrail_denies"] == 0
    assert metrics["guardrail_asks"] == 0
    assert loop.metrics.total_tokens == metrics["total_tokens"]


def test_agent_loop_prefers_provider_usage(tmp_path: Path):
    class UsageLLM:
        def __init__(self) -> None:
            self._step = 0

        def complete(self, messages, tools):
            self._step += 1
            if self._step == 1:
                return ToolCall(
                    Action("u1", "list_dir", {"path": "."}),
                    usage={
                        "prompt_tokens": 120,
                        "completion_tokens": 30,
                        "total_tokens": 150,
                    },
                )
            return FinalText(
                "ok",
                usage={
                    "prompt_tokens": 200,
                    "completion_tokens": 20,
                    "total_tokens": 220,
                },
            )

    loop = _make_loop(tmp_path, UsageLLM())
    asyncio.run(loop.run("list files"))
    done = [e for e in loop.events if e.type == "done"][-1]
    metrics = done.payload["metrics"]
    assert metrics["prompt_tokens"] == 320
    assert metrics["completion_tokens"] == 50
    assert metrics["total_tokens"] == 370


def test_agent_loop_compaction_event_and_metrics(tmp_path: Path):
    loop = _make_loop(tmp_path, MockLLM([FinalText("ok")]))
    messages = _make_conversation(rounds=10)
    # Pre-seed a long history that exceeds the default 6000-token budget.
    loop.messages = messages
    loop.metrics = RunMetrics()
    asyncio.run(loop.continue_turn("now summarize"))
    compacted_events = [e for e in loop.events if e.type == "context_compacted"]
    assert compacted_events
    assert compacted_events[0].payload["tokens_saved"] > 0
    assert loop.metrics.compressed_messages > 0
    assert loop.metrics.tokens_saved > 0
    assert loop.metrics.tokens_saved == compacted_events[0].payload["tokens_saved"]
    assert estimate_tokens("中文测试") > 0
