import asyncio
from pathlib import Path

from safecode_harness.models import Action
from safecode_harness.llm.port import ToolCall, FinalText
from safecode_harness.llm.mock import MockLLM
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail, GuardRules
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.tools.router import ToolRouter
from safecode_harness.loop import AgentLoop


def test_deny_does_not_execute(tmp_path: Path):
    async def run():
        executed = []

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
        loop = AgentLoop(
            workspace=tmp_path,
            llm=llm,
            tools=TrackingRouter(tmp_path),
            fence=WorkspaceFence(tmp_path),
            guardrail=Guardrail(
                GuardRules(
                    deny_patterns=[r"rm\s+-rf\s+/(?:\s|$)"],
                    ask_patterns=[r"rm\s+-rf"],
                )
            ),
            hitl=HITLStateMachine(timeout_sec=0.1),
            max_steps=5,
        )
        await loop.run("do bad thing")
        assert executed == []

    asyncio.run(run())
