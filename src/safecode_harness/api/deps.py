from __future__ import annotations

import asyncio
import json
import re
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from safecode_harness.config import AppConfig
from safecode_harness.credentials.keyring_store import KeyringCredentials
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail, GuardRules
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.llm.mock import MockLLM
from safecode_harness.llm.openai_compat import OpenAICompatLLM
from safecode_harness.llm.port import FinalText, LLMPort, Message
from safecode_harness.loop import AgentLoop
from safecode_harness.models import Event, HITLStatus, Session, SessionStatus
from safecode_harness.observability import RunMetrics
from safecode_harness.persist.store import PersistStore, UserRecord, default_data_dir
from safecode_harness.tools.mcp_client import MCPClient, register_mcp_tools
from safecode_harness.tools.registry import build_default_registry
from safecode_harness.tools.router import ToolRouter

RunnerFn = Callable[[], Awaitable[str]]


def make_session_title(task: str) -> str:
    """Derive a short sidebar/header title from the first user task."""
    text = (task or "").strip()
    if not text:
        return "未命名任务"
    quoted = re.search(r"[「『《\"“](.+?)[」』》\"”]", text)
    if quoted:
        title = quoted.group(1).strip()
    else:
        title = text.splitlines()[0].strip()
    title = re.sub(r"\s+", " ", title)
    title = re.sub(r"^(请|帮我|麻烦|实现|完成|在工作区)\s*", "", title)
    if len(title) > 32:
        title = title[:32].rstrip() + "…"
    return title or "未命名任务"


class AuthBody(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class CreateSessionBody(BaseModel):
    task: str
    workspace: str | None = None
    use_real_llm: bool = False
    model: str | None = None
    base_url: str | None = None


class FollowUpBody(BaseModel):
    message: str = Field(min_length=1)


class CredentialBody(BaseModel):
    api_key: str = Field(min_length=1)


class HitlBody(BaseModel):
    decision: str


class ShellBody(BaseModel):
    command: str = Field(min_length=1)
    session_id: str | None = None
    workspace: str | None = None


class RegenerateBody(BaseModel):
    restore_files: bool = False
    turn: int | None = None


class SessionRuntime:
    def __init__(
        self,
        session: Session,
        loop: AgentLoop,
        llm_mode: str = "mock",
        *,
        user_id: str = "",
        model: str = "",
        base_url: str = "",
    ) -> None:
        self.session = session
        self.loop = loop
        self.task_handle: asyncio.Task[str] | None = None
        self.llm_mode = llm_mode
        self.user_id = user_id
        self.model = model
        self.base_url = base_url
        self._start_lock = asyncio.Lock()
        self._runner: RunnerFn | None = None

    def queue_runner(self, runner: RunnerFn) -> None:
        """Queue a run that starts on the next ensure_started() call."""
        self._runner = runner
        self.task_handle = None

    def is_busy(self) -> bool:
        return self.task_handle is not None and not self.task_handle.done()

    async def ensure_started(self) -> None:
        """Start the pending agent run only after a client is listening."""
        async with self._start_lock:
            if self.is_busy():
                return
            if self._runner is None:
                return
            runner = self._runner
            self._runner = None
            self.task_handle = asyncio.create_task(runner())


def _has_pending_hitl(events: list) -> bool:
    decided: set[str] = set()
    for ev in events:
        if ev.type == "hitl_decision" and ev.payload.get("action_id"):
            decided.add(ev.payload["action_id"])
    for ev in reversed(events):
        if ev.type != "hitl_wait":
            continue
        aid = ev.payload.get("action_id")
        if aid and aid not in decided:
            return True
    return False


def _effective_status(runtime: SessionRuntime) -> str:
    session = runtime.session
    if session.status != SessionStatus.RUNNING:
        return session.status.value
    if _has_pending_hitl(runtime.loop.events):
        return SessionStatus.WAITING_HITL.value
    return session.status.value


def _event_dict(e: Event) -> dict[str, Any]:
    return {
        "type": e.type,
        "payload": e.payload,
        "ts": e.ts.isoformat(),
    }


def _sse_event(e: Event) -> str:
    return f"event: event\ndata: {json.dumps(_event_dict(e), ensure_ascii=False)}\n\n"


def _sse_event_with_id(index: int, e: Event) -> str:
    return (
        f"id: {index}\n"
        f"event: event\n"
        f"data: {json.dumps(_event_dict(e), ensure_ascii=False)}\n\n"
    )


def _sse_status(status: str) -> str:
    return f"event: status\ndata: {json.dumps({'status': status}, ensure_ascii=False)}\n\n"


def _parse_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


def _message_to_dict(m: Message) -> dict[str, Any]:
    data: dict[str, Any] = {"role": m.role, "content": m.content}
    if m.tool_call_id is not None:
        data["tool_call_id"] = m.tool_call_id
    if m.tool_calls is not None:
        data["tool_calls"] = m.tool_calls
    return data


def _message_from_dict(d: dict[str, Any]) -> Message:
    return Message(
        role=str(d.get("role") or "user"),
        content=str(d.get("content") or ""),
        tool_call_id=d.get("tool_call_id"),
        tool_calls=d.get("tool_calls"),
    )


def _loop_meta(loop: AgentLoop) -> dict[str, Any]:
    return {
        "turn_prompts": {str(k): v for k, v in loop.turn_prompts.items()},
        "turn_event_starts": {str(k): v for k, v in loop.turn_event_starts.items()},
        "turn_message_starts": {str(k): v for k, v in loop.turn_message_starts.items()},
        "current_turn": loop._current_turn,
        "metrics": loop.metrics.to_dict(),
    }


def _apply_loop_meta(loop: AgentLoop, meta: dict[str, Any] | None) -> None:
    if not meta:
        return
    prompts = meta.get("turn_prompts") or {}
    loop.turn_prompts = {int(k): str(v) for k, v in prompts.items()}
    starts = meta.get("turn_event_starts") or {}
    loop.turn_event_starts = {int(k): int(v) for k, v in starts.items()}
    msg_starts = meta.get("turn_message_starts") or {}
    loop.turn_message_starts = {int(k): int(v) for k, v in msg_starts.items()}
    if "current_turn" in meta:
        try:
            loop._current_turn = int(meta["current_turn"])
        except (TypeError, ValueError):
            pass
    if isinstance(meta.get("metrics"), dict):
        loop.metrics = RunMetrics.from_dict(meta.get("metrics"))


def _resolve_data_dir(cfg: AppConfig) -> Path:
    raw = (cfg.data_dir or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return default_data_dir()


class AppState:
    """Shared runtime state and persistence helpers for the HTTP layer."""

    def __init__(self, cfg: AppConfig, data_dir: Path) -> None:
        self.cfg = cfg
        self.data_dir = data_dir
        self.creds = KeyringCredentials(data_dir)
        self.store = PersistStore(data_dir)
        # Built-in demo account for local / course use.
        self.store.ensure_user("demo", "demo1234")
        self.sessions: dict[str, SessionRuntime] = {}
        # Per-event-loop semaphores so tests / reloads can safely reuse AppState.
        self._slot_states: dict[
            asyncio.AbstractEventLoop,
            tuple[asyncio.Semaphore, dict[str, asyncio.Semaphore]],
        ] = {}

    def _slot_state(
        self,
    ) -> tuple[asyncio.Semaphore, dict[str, asyncio.Semaphore]]:
        loop = asyncio.get_running_loop()
        state = self._slot_states.get(loop)
        if state is None:
            state = (
                asyncio.Semaphore(max(1, int(self.cfg.max_concurrent_runs))),
                {},
            )
            self._slot_states[loop] = state
        return state

    @asynccontextmanager
    async def execution_slot(self, user_id: str):
        """Limit concurrent agent runs globally and per user."""
        global_sem, user_sems = self._slot_state()
        user_sem = user_sems.get(user_id)
        if user_sem is None:
            user_sem = asyncio.Semaphore(
                max(1, int(self.cfg.max_concurrent_per_user))
            )
            user_sems[user_id] = user_sem
        async with user_sem:
            async with global_sem:
                yield

    def resolve_user(
        self, authorization: str | None, token: str | None
    ) -> UserRecord:
        # EventSource cannot set Authorization; allow ?token= for SSE.
        # No token → demo guest so the WebUI can be used without a login screen.
        access = _parse_bearer(authorization) or (token.strip() if token else None)
        if access:
            user = self.store.user_from_token(access)
            if user is None:
                raise HTTPException(status_code=401, detail="未登录或令牌无效")
            return user
        guest = self.store.verify_user("demo", "demo1234")
        if guest is None:
            guest = self.store.ensure_user("demo", "demo1234")
        return guest

    def persist_runtime(self, runtime: SessionRuntime) -> None:
        session = runtime.session
        self.store.upsert_session(
            session_id=session.id,
            user_id=runtime.user_id,
            title=session.title or make_session_title(session.task),
            task=session.task,
            workspace=session.workspace,
            status=_effective_status(runtime),
            llm_mode=runtime.llm_mode,
            model=runtime.model,
            base_url=runtime.base_url,
            mode=session.mode,
            created_at=session.created_at.isoformat(),
            meta=_loop_meta(runtime.loop),
        )
        self.store.replace_events(
            session.id, [_event_dict(e) for e in runtime.loop.events]
        )
        self.store.replace_messages(
            session.id, [_message_to_dict(m) for m in runtime.loop.messages]
        )

    def attach_persist(self, runtime: SessionRuntime) -> None:
        runtime.loop.emitter.add_listener(
            lambda _ev: self.persist_runtime(runtime)
        )

    def build_llm(
        self,
        llm_mode: str,
        model: str,
        base_url: str,
        *,
        allow_missing_key: bool = False,
    ) -> LLMPort:
        cfg = self.cfg
        if llm_mode != "real":
            return MockLLM([FinalText("restored session (mock)")])
        api_key = self.creds.get_key()
        if not api_key:
            if allow_missing_key:
                return MockLLM([FinalText("API Key 未配置，无法继续真实模型对话")])
            raise HTTPException(
                status_code=400,
                detail="真实 LLM 需要先配置 API Key（页面凭据区或 safecode cred set）",
            )
        return OpenAICompatLLM(
            base_url=(base_url or cfg.llm.base_url).rstrip("/"),
            api_key=api_key,
            model=(model or cfg.llm.model).strip() or cfg.llm.model,
            timeout_sec=cfg.llm.timeout_sec,
            max_retries=2,
        )

    def build_tool_router(self, workspace: Path) -> ToolRouter:
        execution = self.cfg.execution
        mcp_cfg = self.cfg.mcp
        if not getattr(mcp_cfg, "enabled", False):
            return ToolRouter(workspace, execution=execution)
        registry = build_default_registry(workspace, execution)
        command = list(getattr(mcp_cfg, "server_command", []) or [])
        if not command:
            command = [
                sys.executable,
                "-m",
                "safecode_harness.tools.mcp_demo_server",
            ]
        client = MCPClient(command, cwd=workspace)
        try:
            client.initialize()
            register_mcp_tools(
                registry,
                client,
                read_only_only=bool(getattr(mcp_cfg, "read_only", True)),
            )
            return ToolRouter(
                workspace,
                execution=execution,
                registry=registry,
                mcp_client=client,
            )
        except Exception:
            client.close()
            return ToolRouter(
                workspace, execution=execution, registry=registry
            )

    def build_loop(
        self,
        workspace: Path,
        session_id: str,
        llm: LLMPort,
    ) -> AgentLoop:
        cfg = self.cfg

        def _on_pending(
            action_id: str,
            tool: str | None,
            args: dict[str, Any] | None,
        ) -> None:
            self.store.record_hitl_pending(
                session_id, action_id, tool or "", args or {}
            )

        def _on_decision(
            action_id: str,
            status: HITLStatus,
            decided_by: str,
            decided_at: datetime | None,
        ) -> None:
            self.store.update_hitl_decision(
                session_id,
                action_id,
                status.value,
                decided_by=decided_by,
                decided_at=decided_at.isoformat() if decided_at else None,
            )

        return AgentLoop(
            workspace=workspace,
            llm=llm,
            tools=self.build_tool_router(workspace),
            fence=WorkspaceFence(workspace),
            guardrail=Guardrail(
                GuardRules(
                    deny_patterns=list(cfg.guardrails.deny_patterns),
                    ask_patterns=list(cfg.guardrails.ask_patterns),
                )
            ),
            hitl=HITLStateMachine(
                timeout_sec=cfg.hitl.timeout_sec,
                on_pending=_on_pending,
                on_decision=_on_decision,
            ),
            max_steps=cfg.max_steps,
            session_id=session_id,
        )

    def hydrate_runtime(self, session_id: str, user: UserRecord) -> SessionRuntime:
        cfg = self.cfg
        bundle = self.store.load_session_bundle(session_id, user.id)
        if bundle is None:
            raise HTTPException(status_code=404, detail="session not found")
        rec = bundle.session
        status_value = rec.status
        if status_value in {
            SessionStatus.RUNNING.value,
            SessionStatus.WAITING_HITL.value,
        }:
            status_value = SessionStatus.CANCELLED.value
            self.store.update_session_status(session_id, user.id, status_value)
            # Close any pending approvals left behind by the previous process.
            self.store.close_pending_hitl_decisions(session_id, status="timeout")

        workspace = Path(rec.workspace).resolve()
        workspace.mkdir(parents=True, exist_ok=True)
        llm = self.build_llm(
            rec.llm_mode, rec.model, rec.base_url, allow_missing_key=True
        )
        loop = self.build_loop(workspace, session_id, llm)

        restored: list[Event] = []
        for raw in bundle.events:
            ts_raw = raw.get("ts")
            ts = None
            if isinstance(ts_raw, str) and ts_raw:
                try:
                    ts = datetime.fromisoformat(ts_raw)
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                except ValueError:
                    ts = None
            restored.append(
                Event(
                    session_id=session_id,
                    type=str(raw.get("type") or "unknown"),
                    payload=dict(raw.get("payload") or {}),
                    ts=ts or datetime.now(timezone.utc),
                )
            )
        loop.emitter.load_events(restored)
        loop.messages = [_message_from_dict(m) for m in bundle.messages]
        _apply_loop_meta(loop, rec.meta)

        try:
            created_at = datetime.fromisoformat(rec.created_at)
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
        except ValueError:
            created_at = datetime.now(timezone.utc)

        session = Session(
            id=session_id,
            task=rec.task,
            workspace=str(workspace),
            mode=rec.mode or cfg.mode,
            title=rec.title,
            status=SessionStatus(status_value),
            created_at=created_at,
        )
        runtime = SessionRuntime(
            session,
            loop,
            rec.llm_mode,
            user_id=user.id,
            model=rec.model,
            base_url=rec.base_url,
        )
        self.attach_persist(runtime)
        self.persist_runtime(runtime)
        self.sessions[session_id] = runtime
        return runtime

    def get_runtime(self, session_id: str, user: UserRecord) -> SessionRuntime:
        runtime = self.sessions.get(session_id)
        if runtime is not None:
            if runtime.user_id != user.id:
                raise HTTPException(status_code=404, detail="session not found")
            return runtime
        return self.hydrate_runtime(session_id, user)

    def wrap_runner(self, runtime: SessionRuntime, runner: RunnerFn) -> RunnerFn:
        async def _wrapped() -> str:
            try:
                return await runner()
            finally:
                self.persist_runtime(runtime)

        return _wrapped

    def normalize_workspace_root(self, raw: str) -> Path:
        root = Path(raw).expanduser().resolve()
        if not root.exists():
            raise HTTPException(status_code=400, detail=f"workspace not found: {root}")
        if not root.is_dir():
            raise HTTPException(
                status_code=400, detail=f"workspace is not a directory: {root}"
            )
        return root

    def resolve_workspace(
        self,
        session_id: str | None,
        user: UserRecord | None,
        workspace_override: str | None = None,
    ) -> Path:
        cfg = self.cfg
        if session_id:
            if user is None:
                raise HTTPException(status_code=401, detail="未登录或令牌无效")
            runtime = self.get_runtime(session_id, user)
            return Path(runtime.session.workspace).resolve()
        if cfg.mode == "demo":
            return self.normalize_workspace_root(cfg.workspace)
        raw = (workspace_override or cfg.workspace).strip()
        if not raw:
            raw = cfg.workspace
        return self.normalize_workspace_root(raw)


def get_state(request: Request) -> AppState:
    return request.app.state.app_state


def require_user(
    state: AppState = Depends(get_state),
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> UserRecord:
    return state.resolve_user(authorization, token)
