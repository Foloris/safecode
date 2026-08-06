from pathlib import Path

from safecode_harness.models import MemoryRecord
from safecode_harness.memory.file_memory import FileMemory


def test_recent_returns_latest(tmp_path: Path):
    mem = FileMemory(tmp_path)
    mem.add(MemoryRecord(id="1", kind="summary", text="first", tags=["a"]))
    mem.add(MemoryRecord(id="2", kind="summary", text="second", tags=["b"]))
    recent = mem.recent(1)
    assert len(recent) == 1
    assert recent[0].id == "2"
    assert recent[0].text == "second"


def test_search_by_tag(tmp_path: Path):
    mem = FileMemory(tmp_path)
    mem.add(MemoryRecord(id="1", kind="convention", text="use pytest", tags=["test", "style"]))
    mem.add(MemoryRecord(id="2", kind="decision", text="deny rm", tags=["security"]))
    found = mem.search("security")
    assert len(found) == 1
    assert found[0].id == "2"


def test_loop_injects_and_persists_memory(tmp_path: Path):
    import asyncio

    from safecode_harness.governance.fence import WorkspaceFence
    from safecode_harness.governance.guardrail import Guardrail, GuardRules
    from safecode_harness.governance.hitl import HITLStateMachine
    from safecode_harness.llm.mock import MockLLM
    from safecode_harness.llm.port import FinalText
    from safecode_harness.loop import AgentLoop
    from safecode_harness.tools.router import ToolRouter

    mem = FileMemory(tmp_path)
    mem.add(
        MemoryRecord(
            id="seed",
            kind="convention",
            text="prefer pytest -q",
            tags=["test"],
        )
    )
    llm = MockLLM([FinalText("all good")])
    loop = AgentLoop(
        workspace=tmp_path,
        llm=llm,
        tools=ToolRouter(tmp_path),
        fence=WorkspaceFence(tmp_path),
        guardrail=Guardrail(GuardRules(deny_patterns=[], ask_patterns=[])),
        hitl=HITLStateMachine(timeout_sec=0.1),
        memory=mem,
    )
    out = asyncio.run(loop.run("noop"))
    assert out == "all good"
    assert "prefer pytest -q" in loop.messages[0].content
    recent = mem.recent(1)
    assert recent and "all good" in recent[0].text
