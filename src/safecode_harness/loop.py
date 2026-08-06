from __future__ import annotations

import uuid
from pathlib import Path

from safecode_harness.events import EventEmitter
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.llm.port import FinalText, LLMPort, Message, ToolCall, ToolSpec
from safecode_harness.memory.file_memory import FileMemory
from safecode_harness.models import Event, HITLStatus, MemoryRecord, VerdictKind
from safecode_harness.tools.router import ToolRouter

_DEFAULT_TOOLS: list[ToolSpec] = [
    ToolSpec(
        "read_file",
        "Read a text file. path is relative to the workspace root (use 'README.md', not a repo-prefixed path).",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    ),
    ToolSpec(
        "write_file",
        "Create or overwrite a text file. path is relative to the workspace root.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    ),
    ToolSpec(
        "list_dir",
        "List files in a directory. path is relative to the workspace root; use '.' for the root.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}},
        },
    ),
    ToolSpec(
        "run_shell",
        "Run a shell command with cwd already set to the workspace root.",
        {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    ),
    ToolSpec(
        "run_tests",
        "Run the project test command (default pytest)",
        {
            "type": "object",
            "properties": {"command": {"type": "string"}},
        },
    ),
]


def _system_prompt(workspace: Path, memory_notes: str = "") -> str:
    root = workspace.resolve()
    text = (
        "You are SafeCode, a coding agent confined to one workspace.\n"
        f"Workspace root (already chrooted): {root}\n"
        "All tool paths are relative to this root. Use path='.' to list the root. "
        "Do NOT prefix paths with examples/sandbox_repo or the workspace folder name — "
        "you are already inside it.\n"
        "Use tools to inspect and edit files, run commands, and run tests. "
        "Prefer small steps. When finished, reply with a short final answer and no tool call."
    )
    if memory_notes:
        text = f"{text}\n\n{memory_notes}"
    return text


class AgentLoop:
    def __init__(
        self,
        workspace: Path,
        llm: LLMPort,
        tools: ToolRouter,
        fence: WorkspaceFence,
        guardrail: Guardrail,
        hitl: HITLStateMachine,
        max_steps: int = 30,
        session_id: str | None = None,
        memory: FileMemory | None = None,
        memory_recent_n: int = 5,
    ) -> None:
        self.workspace = workspace
        self.llm = llm
        self.tools = tools
        self.fence = fence
        self.guardrail = guardrail
        self.hitl = hitl
        self.max_steps = max_steps
        self.memory = memory or FileMemory(workspace)
        self.memory_recent_n = memory_recent_n
        self._session_id = session_id or str(uuid.uuid4())
        self._emitter = EventEmitter(self._session_id)
        self.messages: list[Message] = []
        self.events: list[Event] = self._emitter.events

    def _memory_notes(self) -> str:
        records = self.memory.recent(self.memory_recent_n)
        if not records:
            return ""
        lines = ["Workspace memory (recent, not full history):"]
        for rec in records:
            lines.append(f"- [{rec.kind}] {rec.text}")
        return "\n".join(lines)

    def _remember_summary(self, content: str) -> None:
        text = (content or "").strip()
        if not text:
            return
        self.memory.add(
            MemoryRecord(
                id=str(uuid.uuid4())[:8],
                kind="summary",
                text=text[:500],
                tags=["session", "done"],
            )
        )

    async def run(self, task: str) -> str:
        self.messages = [
            Message(
                role="system",
                content=_system_prompt(self.workspace, self._memory_notes()),
            ),
            Message(role="user", content=task),
        ]

        for _ in range(self.max_steps):
            result = self.llm.complete(self.messages, _DEFAULT_TOOLS)

            if isinstance(result, FinalText):
                self._emitter.emit("done", {"content": result.content})
                self._remember_summary(result.content)
                return result.content

            if not isinstance(result, ToolCall):
                continue

            action = result.action
            self._emitter.emit(
                "action_proposed",
                {"action_id": action.id, "tool": action.tool, "args": action.args},
            )
            self.messages.append(
                Message(
                    role="assistant",
                    content=f"tool_call {action.tool} {action.args}",
                )
            )

            fence_verdict = self.fence.check(action)
            if fence_verdict is not None:
                self._emit_guard_verdict(action.id, fence_verdict.kind.value, fence_verdict.reason)
                self.messages.append(
                    Message(
                        role="tool",
                        content=f"blocked by fence: {fence_verdict.reason}",
                    )
                )
                continue

            guard_verdict = self.guardrail.classify(action)
            self._emit_guard_verdict(
                action.id, guard_verdict.kind.value, guard_verdict.reason
            )

            if guard_verdict.kind == VerdictKind.DENY:
                self.messages.append(
                    Message(
                        role="tool",
                        content=f"blocked by guardrail: {guard_verdict.reason}",
                    )
                )
                continue

            if guard_verdict.kind == VerdictKind.ASK:
                self._emitter.emit(
                    "hitl_wait",
                    {"action_id": action.id, "tool": action.tool, "args": action.args},
                )
                decision = await self.hitl.request(action.id)
                self._emitter.emit(
                    "hitl_decision",
                    {
                        "action_id": action.id,
                        "status": decision.status.value,
                    },
                )
                if decision.status != HITLStatus.APPROVED:
                    reason = f"hitl {decision.status.value}"
                    self.messages.append(
                        Message(role="tool", content=f"blocked by hitl: {reason}")
                    )
                    continue

            tool_result = self.tools.execute(action)
            self._emitter.emit(
                "tool_result",
                {"action_id": action.id, "tool": action.tool, "result": tool_result},
            )
            self.messages.append(Message(role="tool", content=tool_result))

        msg = f"max_steps ({self.max_steps}) reached"
        self._emitter.emit("error", {"reason": msg})
        return msg

    def _emit_guard_verdict(self, action_id: str, kind: str, reason: str) -> None:
        self._emitter.emit(
            "guard_verdict",
            {"action_id": action_id, "kind": kind, "reason": reason},
        )
