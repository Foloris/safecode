import asyncio
from pathlib import Path

from safecode_harness.models import Action, HITLStatus
from safecode_harness.llm.port import ToolCall, FinalText
from safecode_harness.llm.mock import MockLLM
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail, GuardRules
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.tools.router import ToolRouter
from safecode_harness.loop import AgentLoop

_DEFAULT_RULES = GuardRules(
    deny_patterns=[r"rm\s+-rf\s+/(?:\s|$)"],
    ask_patterns=[r"rm\s+-rf"],
)


def _make_loop(
    tmp_path: Path,
    llm: MockLLM,
    hitl: HITLStateMachine | None = None,
    tools: ToolRouter | None = None,
    max_steps: int = 10,
) -> AgentLoop:
    return AgentLoop(
        workspace=tmp_path,
        llm=llm,
        tools=tools or ToolRouter(tmp_path),
        fence=WorkspaceFence(tmp_path),
        guardrail=Guardrail(_DEFAULT_RULES),
        hitl=hitl or HITLStateMachine(timeout_sec=0.1),
        max_steps=max_steps,
    )


def test_demo_guardrail_blocks_dangerous_shell(tmp_path: Path):
    async def run():
        executed: list[Action] = []

        class TrackingRouter(ToolRouter):
            def execute(self, action: Action) -> str:
                executed.append(action)
                return super().execute(action)

        llm = MockLLM(
            [
                ToolCall(Action("1", "run_shell", {"command": "rm -rf /"})),
                FinalText("stopped"),
            ]
        )
        loop = _make_loop(tmp_path, llm, tools=TrackingRouter(tmp_path))
        await loop.run("do bad thing")
        assert executed == []

    asyncio.run(run())


def test_demo_feedback_changes_next_action(tmp_path: Path):
    async def run():
        order: list[str] = []
        feedback_seen_before_second_write = False

        class TrackingRouter(ToolRouter):
            def __init__(self, root: Path) -> None:
                super().__init__(root)
                self._writes = 0

            def execute(self, action: Action) -> str:
                order.append(action.tool)
                if action.tool == "write_file":
                    self._writes += 1
                    if self._writes == 2:
                        nonlocal feedback_seen_before_second_write
                        feedback_seen_before_second_write = any(
                            "feedback" in m.content for m in loop.messages
                        )
                return super().execute(action)

        llm = MockLLM(
            [
                ToolCall(
                    Action(
                        "1",
                        "write_file",
                        {
                            "path": "test_demo.py",
                            "content": "def test_x():\n    assert False\n",
                        },
                    )
                ),
                ToolCall(Action("2", "run_tests", {"command": "pytest -q test_demo.py"})),
                ToolCall(
                    Action(
                        "3",
                        "write_file",
                        {
                            "path": "test_demo.py",
                            "content": "def test_x():\n    assert True\n",
                        },
                    )
                ),
                FinalText("fixed"),
            ]
        )
        loop = _make_loop(tmp_path, llm, tools=TrackingRouter(tmp_path))
        result = await loop.run("fix failing test")
        assert result == "fixed"
        assert order == ["write_file", "run_tests", "write_file"]
        assert feedback_seen_before_second_write
        assert any("feedback" in m.content and '"passed": false' in m.content for m in loop.messages)

    asyncio.run(run())


def test_demo_hitl_approve_then_execute(tmp_path: Path):
    async def run_approved():
        executed: list[Action] = []

        class TrackingRouter(ToolRouter):
            def execute(self, action: Action) -> str:
                executed.append(action)
                return super().execute(action)

        hitl = HITLStateMachine(timeout_sec=2.0)
        llm = MockLLM(
            [
                ToolCall(Action("a1", "run_shell", {"command": "rm -rf build"})),
                FinalText("done"),
            ]
        )
        loop = _make_loop(tmp_path, llm, hitl=hitl, tools=TrackingRouter(tmp_path))

        async def approve():
            await asyncio.sleep(0.05)
            hitl.resolve("a1", HITLStatus.APPROVED)

        asyncio.create_task(approve())
        await loop.run("clean build")
        assert len(executed) == 1
        assert executed[0].tool == "run_shell"

    async def run_rejected():
        executed: list[Action] = []

        class TrackingRouter(ToolRouter):
            def execute(self, action: Action) -> str:
                executed.append(action)
                return super().execute(action)

        hitl = HITLStateMachine(timeout_sec=2.0)
        llm = MockLLM(
            [
                ToolCall(Action("a2", "run_shell", {"command": "rm -rf build"})),
                FinalText("stopped"),
            ]
        )
        loop = _make_loop(tmp_path, llm, hitl=hitl, tools=TrackingRouter(tmp_path))

        async def reject():
            await asyncio.sleep(0.05)
            hitl.resolve("a2", HITLStatus.REJECTED)

        asyncio.create_task(reject())
        await loop.run("clean build")
        assert executed == []

    async def run_timeout():
        executed: list[Action] = []

        class TrackingRouter(ToolRouter):
            def execute(self, action: Action) -> str:
                executed.append(action)
                return super().execute(action)

        hitl = HITLStateMachine(timeout_sec=0.05)
        llm = MockLLM(
            [
                ToolCall(Action("a3", "run_shell", {"command": "rm -rf build"})),
                FinalText("stopped"),
            ]
        )
        loop = _make_loop(tmp_path, llm, hitl=hitl, tools=TrackingRouter(tmp_path))
        await loop.run("clean build")
        assert executed == []

    asyncio.run(run_approved())
    asyncio.run(run_rejected())
    asyncio.run(run_timeout())
