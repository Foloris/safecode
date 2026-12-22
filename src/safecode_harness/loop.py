from __future__ import annotations

import asyncio
import json
import time
import uuid
from pathlib import Path

from safecode_harness.events import EventEmitter
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.llm.openai_compat import parse_pseudo_tool_call
from safecode_harness.llm.port import FinalText, LLMPort, Message, ToolCall, ToolSpec
from safecode_harness.memory.context_compactor import compact_messages
from safecode_harness.memory.file_memory import FileMemory
from safecode_harness.models import Action, Event, HITLStatus, MemoryRecord, VerdictKind
from safecode_harness.observability import (
    RunMetrics,
    estimate_messages_tokens,
    estimate_tokens,
)
from safecode_harness.tools.registry import (
    BUILTIN_TOOL_SPECS as _DEFAULT_TOOLS,
)
from safecode_harness.tools.registry import ToolRegistry
from safecode_harness.tools.router import ToolRouter
from safecode_harness.workspace_snapshot import capture_workspace, restore_workspace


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
        self.metrics = RunMetrics()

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
        self.metrics = RunMetrics()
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
            self.metrics.steps += 1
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

            llm_messages, compact_stats = compact_messages(self.messages)
            if compact_stats.get("compressed_messages", 0) > 0:
                self.metrics.compressed_messages = max(
                    self.metrics.compressed_messages,
                    int(compact_stats["compressed_messages"]),
                )
                self.metrics.tokens_saved += int(compact_stats.get("tokens_saved", 0))
                await self._emit("context_compacted", compact_stats)

            llm_started = time.perf_counter()
            result = await asyncio.to_thread(
                self.llm.complete, llm_messages, self._tool_specs()
            )
            self.metrics.llm_latency_ms += (time.perf_counter() - llm_started) * 1000.0
            self._record_llm_usage(result, llm_messages)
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
                    result = ToolCall(recovered.action, usage=result.usage)
                else:
                    await self._emit(
                        "done",
                        {
                            "content": result.content,
                            "turn": turn,
                            "metrics": self.metrics.to_dict(),
                        },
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
                self.metrics.guardrail_denies += 1
                await self._emit_guard_verdict(
                    action.id, fence_verdict.kind.value, fence_verdict.reason, turn
                )
                self._append_tool_result(
                    action.id, f"blocked by fence: {fence_verdict.reason}"
                )
                continue

            guard_verdict = self.guardrail.classify(action)
            if guard_verdict.kind == VerdictKind.DENY:
                self.metrics.guardrail_denies += 1
            elif guard_verdict.kind == VerdictKind.ASK:
                self.metrics.guardrail_asks += 1
            await self._emit_guard_verdict(
                action.id, guard_verdict.kind.value, guard_verdict.reason, turn
            )

            if guard_verdict.kind == VerdictKind.DENY:
                self._append_tool_result(
                    action.id, f"blocked by guardrail: {guard_verdict.reason}"
                )
                continue

            if guard_verdict.kind == VerdictKind.ASK:
                self.hitl.mark_pending(action.id, action.tool, action.args)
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

            tool_started = time.perf_counter()
            try:
                tool_result = await asyncio.to_thread(self.tools.execute, action)
            except Exception as exc:  # noqa: BLE001 — surface to model, don't kill turn
                tool_result = f"error: tool execution failed: {exc}"
            finally:
                self.metrics.tool_latency_ms += (
                    time.perf_counter() - tool_started
                ) * 1000.0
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

    def _tool_specs(self) -> list[ToolSpec]:
        """Read tool schemas from the registry/router (fallback: built-ins)."""
        if isinstance(self.tools, ToolRegistry):
            return self.tools.specs()
        specs_fn = getattr(self.tools, "specs", None)
        if callable(specs_fn):
            try:
                specs = specs_fn()
                if specs:
                    return list(specs)
            except Exception:
                pass
        return list(_DEFAULT_TOOLS)

    def _record_llm_usage(self, result: object, llm_messages: list[Message]) -> None:
        usage = getattr(result, "usage", None)
        prompt = completion = total = 0
        if isinstance(usage, dict):
            try:
                prompt = int(usage.get("prompt_tokens") or 0)
                completion = int(usage.get("completion_tokens") or 0)
                total = int(usage.get("total_tokens") or 0)
            except (TypeError, ValueError):
                prompt = completion = total = 0
        if prompt <= 0 and completion <= 0 and total <= 0:
            prompt = estimate_messages_tokens(llm_messages)
            if isinstance(result, ToolCall):
                completion = estimate_tokens(
                    result.action.tool
                    + json.dumps(result.action.args, ensure_ascii=False)
                )
            elif isinstance(result, FinalText):
                completion = estimate_tokens(result.content)
            total = prompt + completion
        else:
            if total <= 0:
                total = prompt + completion
            if prompt <= 0:
                prompt = max(0, total - completion)
            if completion <= 0:
                completion = max(0, total - prompt)
        self.metrics.prompt_tokens += prompt
        self.metrics.completion_tokens += completion
        self.metrics.total_tokens += total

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
