from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path

from safecode_harness.events import EventEmitter
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.llm.openai_compat import parse_pseudo_tool_call
from safecode_harness.llm.port import FinalText, LLMPort, Message, ToolCall, ToolSpec
from safecode_harness.memory.file_memory import FileMemory
from safecode_harness.models import Action, Event, HITLStatus, MemoryRecord, VerdictKind
from safecode_harness.tools.router import ToolRouter
from safecode_harness.workspace_snapshot import capture_workspace, restore_workspace

_DEFAULT_TOOLS: list[ToolSpec] = [
    ToolSpec(
        "read_file",
        "Read a text file. path is relative to the workspace root (not the host repo).",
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
        "apply_patch",
        "Replace an exact snippet in an existing file. Prefer this over write_file for targeted edits.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
                "replace_all": {"type": "boolean"},
            },
            "required": ["path", "old_text", "new_text"],
        },
    ),
    ToolSpec(
        "list_dir",
        "List files in a directory. Use path '.' for the workspace root.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}},
        },
    ),
    ToolSpec(
        "run_shell",
        "Run a shell command with cwd set to the workspace root. "
        "On Windows use cmd syntax: alu.exe not ./alu; gcc -o alu.exe alu.c.",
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
        "You are SafeCode, a coding agent confined to one workspace. "
        f"Workspace root: {root}. "
        "All file tool paths are relative to this workspace root. "
        "Use path '.' to list the workspace. "
        "Do not prefix paths with the workspace folder name "
        "(for example do not pass examples/sandbox_repo when that is already the root). "
        "Use tools to inspect and edit files, run commands, and run tests. "
        "Before editing, proactively list_dir and read_file to understand the workspace; "
        "use run_shell yourself to compile, run, and verify — do not wait to be told. "
        "Prefer small steps. When finished, reply with 2–4 plain sentences and no tool call; "
        "do not paste full source code in the final answer; "
        "never write fake lines like 'tool_call run_shell {...}' as plain text — use real tool calls. "
        "On Windows shells: do not use ./prog — run prog.exe or full path instead. "
        "Shell cwd is already the workspace root; do not cd to absolute host paths."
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
        max_steps: int = 0,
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
        # 0 or negative => no step limit
        self.max_steps = max_steps
        self.memory = memory or FileMemory(workspace)
        self.memory_recent_n = memory_recent_n
        self._session_id = session_id or str(uuid.uuid4())
        self._emitter = EventEmitter(self._session_id)
        self._current_turn = 0
        self._cancel_requested = False
        self.turn_snapshots: dict[int, dict[str, str]] = {}
        self.turn_event_starts: dict[int, int] = {}
        self.turn_message_starts: dict[int, int] = {}
        self.turn_prompts: dict[int, str] = {}
        self.messages: list[Message] = []
        self.events: list[Event] = self._emitter.events

    @property
    def emitter(self) -> EventEmitter:
        return self._emitter

    def request_cancel(self) -> None:
        self._cancel_requested = True
        for action_id, decision in list(self.hitl._decisions.items()):
            if decision.status == HITLStatus.PENDING:
                self.hitl.resolve(action_id, HITLStatus.REJECTED)

    def clear_cancel(self) -> None:
        self._cancel_requested = False

    def _begin_turn(self, turn: int, prompt: str) -> None:
        self.turn_prompts[turn] = prompt
        self.turn_event_starts[turn] = len(self.events)
        self.turn_message_starts[turn] = len(self.messages)
        self.turn_snapshots[turn] = capture_workspace(self.workspace)

    def prepare_regenerate(self, turn: int, restore_files: bool) -> str:
        if turn not in self.turn_prompts:
            raise ValueError(f"unknown turn: {turn}")
        prompt = self.turn_prompts[turn]
        ev0 = self.turn_event_starts[turn]
        msg0 = self.turn_message_starts[turn]
        del self._emitter.events[ev0:]
        self.messages = self.messages[:msg0]
        if restore_files and turn in self.turn_snapshots:
            restore_workspace(self.workspace, self.turn_snapshots[turn])
        for store in (
            self.turn_snapshots,
            self.turn_event_starts,
            self.turn_message_starts,
            self.turn_prompts,
        ):
            for t in [k for k in store if k >= turn]:
                del store[t]
        self.clear_cancel()
        return prompt

    def last_turn(self) -> int | None:
        if not self.turn_prompts:
            return None
        return max(self.turn_prompts)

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

    async def _emit(self, type: str, payload: dict) -> None:
        """Emit an event and yield so SSE/poll clients can flush mid-run."""
        self._emitter.emit(type, payload)
        await asyncio.sleep(0)

    async def run(self, task: str) -> str:
        self.clear_cancel()
        self.messages = [
            Message(
                role="system",
                content=_system_prompt(self.workspace, self._memory_notes()),
            ),
        ]
        self._current_turn = 1
        self._begin_turn(1, task)
        self.messages.append(Message(role="user", content=task))
        await self._emit("user_message", {"content": task, "turn": 1})
        return await self._agent_steps()

    async def continue_turn(self, message: str) -> str:
        """Append a follow-up user message and continue the same conversation."""
        text = (message or "").strip()
        if not text:
            raise ValueError("message must not be empty")
        if not self.messages:
            return await self.run(text)
        self.clear_cancel()
        turn = 1 + sum(1 for m in self.messages if m.role == "user")
        self._current_turn = turn
        self._begin_turn(turn, text)
        self.messages.append(Message(role="user", content=text))
        await self._emit("user_message", {"content": text, "turn": turn})
        return await self._agent_steps()

    async def _agent_steps(self) -> str:
        """Run tool/LLM steps for the current question; step index resets each turn."""
        turn = self._current_turn or 1
        step_idx = 0
        while True:
            if self._cancel_requested:
                await self._emit(
                    "cancelled",
                    {"turn": turn, "reason": "user_paused"},
                )
                return "cancelled"
            if self.max_steps > 0 and step_idx >= self.max_steps:
                msg = f"max_steps ({self.max_steps}) reached"
                await self._emit("error", {"reason": msg, "turn": turn})
                return msg
            step_idx += 1
            await self._emit(
                "step_start",
                {"step": step_idx, "turn": turn},
            )
            if self._cancel_requested:
                await self._emit(
                    "cancelled",
                    {"turn": turn, "reason": "user_paused"},
                )
                return "cancelled"
            result = await asyncio.to_thread(
                self.llm.complete, self.messages, _DEFAULT_TOOLS
            )
            if self._cancel_requested:
                await self._emit(
                    "cancelled",
                    {"turn": turn, "reason": "user_paused"},
                )
                return "cancelled"

            if isinstance(result, FinalText):
                # Model sometimes emits transcript-style "tool_call ..." as text.
                recovered = parse_pseudo_tool_call(result.content)
                if recovered is not None:
                    result = recovered
                else:
                    await self._emit(
                        "done",
                        {"content": result.content, "turn": turn},
                    )
                    self._remember_summary(result.content)
                    return result.content

            if not isinstance(result, ToolCall):
                continue

            action = result.action
            await self._emit(
                "action_proposed",
                {
                    "action_id": action.id,
                    "tool": action.tool,
                    "args": action.args,
                    "turn": turn,
                    "step": step_idx,
                },
            )
            self._append_assistant_tool_call(action)

            fence_verdict = self.fence.check(action)
            if fence_verdict is not None:
                await self._emit_guard_verdict(
                    action.id, fence_verdict.kind.value, fence_verdict.reason, turn
                )
                self._append_tool_result(
                    action.id, f"blocked by fence: {fence_verdict.reason}"
                )
                continue

            guard_verdict = self.guardrail.classify(action)
            await self._emit_guard_verdict(
                action.id, guard_verdict.kind.value, guard_verdict.reason, turn
            )

            if guard_verdict.kind == VerdictKind.DENY:
                self._append_tool_result(
                    action.id, f"blocked by guardrail: {guard_verdict.reason}"
                )
                continue

            if guard_verdict.kind == VerdictKind.ASK:
                await self._emit(
                    "hitl_wait",
                    {
                        "action_id": action.id,
                        "tool": action.tool,
                        "args": action.args,
                        "turn": turn,
                    },
                )
                decision = await self.hitl.request(action.id)
                if self._cancel_requested:
                    await self._emit(
                        "cancelled",
                        {"turn": turn, "reason": "user_paused"},
                    )
                    return "cancelled"
                await self._emit(
                    "hitl_decision",
                    {
                        "action_id": action.id,
                        "status": decision.status.value,
                        "turn": turn,
                    },
                )
                if decision.status != HITLStatus.APPROVED:
                    reason = f"hitl {decision.status.value}"
                    self._append_tool_result(action.id, f"blocked by hitl: {reason}")
                    continue

            try:
                tool_result = await asyncio.to_thread(self.tools.execute, action)
            except Exception as exc:  # noqa: BLE001 — surface to model, don't kill turn
                tool_result = f"error: tool execution failed: {exc}"
            await self._emit(
                "tool_result",
                {
                    "action_id": action.id,
                    "tool": action.tool,
                    "result": tool_result,
                    "turn": turn,
                    "step": step_idx,
                },
            )
            self._append_tool_result(action.id, tool_result)

    def _append_assistant_tool_call(self, action: Action) -> None:
        self.messages.append(
            Message(
                role="assistant",
                content="",
                tool_calls=[
                    {
                        "id": action.id,
                        "type": "function",
                        "function": {
                            "name": action.tool,
                            "arguments": json.dumps(action.args, ensure_ascii=False),
                        },
                    }
                ],
            )
        )

    def _append_tool_result(self, action_id: str, content: str) -> None:
        self.messages.append(
            Message(role="tool", content=content, tool_call_id=action_id)
        )

    async def _emit_guard_verdict(
        self, action_id: str, kind: str, reason: str, turn: int | None = None
    ) -> None:
        payload = {"action_id": action_id, "kind": kind, "reason": reason}
        if turn is not None:
            payload["turn"] = turn
        await self._emit("guard_verdict", payload)
