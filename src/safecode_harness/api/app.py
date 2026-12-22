from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from safecode_harness.config import AppConfig, load_config
from safecode_harness.credentials.keyring_store import KeyringCredentials
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail, GuardRules
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.llm.mock import MockLLM
from safecode_harness.llm.openai_compat import OpenAICompatLLM
from safecode_harness.llm.port import FinalText, LLMPort, Message, ToolCall
from safecode_harness.loop import AgentLoop
from safecode_harness.models import Action, Event, HITLStatus, Session, SessionStatus
from safecode_harness.persist.store import PersistStore, UserRecord, default_data_dir
from safecode_harness.tools import shell as shell_tools
from safecode_harness.tools.paths import resolve_in_workspace
from safecode_harness.tools.router import ToolRouter

WEB_DIR = Path(__file__).resolve().parents[3] / "web"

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


def _resolve_data_dir(cfg: AppConfig) -> Path:
    raw = (cfg.data_dir or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return default_data_dir()


def create_app(config: AppConfig | None = None) -> FastAPI:
    cfg = config or load_config()
    data_dir = _resolve_data_dir(cfg)
    creds = KeyringCredentials(data_dir)
    store = PersistStore(data_dir)
    # Built-in demo account for local / course use.
    store.ensure_user("demo", "demo1234")
    sessions: dict[str, SessionRuntime] = {}

    app = FastAPI(title="SafeCode Harness")
    app.state.config = cfg
    app.state.creds = creds
    app.state.sessions = sessions
    app.state.store = store

    def require_user(
        authorization: str | None = Header(default=None),
        token: str | None = Query(default=None),
    ) -> UserRecord:
        # EventSource cannot set Authorization; allow ?token= for SSE.
        # No token → demo guest so the WebUI can be used without a login screen.
        access = _parse_bearer(authorization) or (token.strip() if token else None)
        if access:
            user = store.user_from_token(access)
            if user is None:
                raise HTTPException(status_code=401, detail="未登录或令牌无效")
            return user
        guest = store.verify_user("demo", "demo1234")
        if guest is None:
            guest = store.ensure_user("demo", "demo1234")
        return guest

    def persist_runtime(runtime: SessionRuntime) -> None:
        session = runtime.session
        store.upsert_session(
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
        store.replace_events(
            session.id, [_event_dict(e) for e in runtime.loop.events]
        )
        store.replace_messages(
            session.id, [_message_to_dict(m) for m in runtime.loop.messages]
        )

    def attach_persist(runtime: SessionRuntime) -> None:
        runtime.loop.emitter.add_listener(lambda _ev: persist_runtime(runtime))

    def build_llm(
        llm_mode: str,
        model: str,
        base_url: str,
        *,
        allow_missing_key: bool = False,
    ) -> LLMPort:
        if llm_mode != "real":
            return MockLLM([FinalText("restored session (mock)")])
        api_key = creds.get_key()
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

    def build_loop(
        workspace: Path,
        session_id: str,
        llm: LLMPort,
    ) -> AgentLoop:
        return AgentLoop(
            workspace=workspace,
            llm=llm,
            tools=ToolRouter(workspace),
            fence=WorkspaceFence(workspace),
            guardrail=Guardrail(
                GuardRules(
                    deny_patterns=list(cfg.guardrails.deny_patterns),
                    ask_patterns=list(cfg.guardrails.ask_patterns),
                )
            ),
            hitl=HITLStateMachine(timeout_sec=cfg.hitl.timeout_sec),
            max_steps=cfg.max_steps,
            session_id=session_id,
        )

    def hydrate_runtime(session_id: str, user: UserRecord) -> SessionRuntime:
        bundle = store.load_session_bundle(session_id, user.id)
        if bundle is None:
            raise HTTPException(status_code=404, detail="session not found")
        rec = bundle.session
        status_value = rec.status
        if status_value in {
            SessionStatus.RUNNING.value,
            SessionStatus.WAITING_HITL.value,
        }:
            status_value = SessionStatus.CANCELLED.value
            store.update_session_status(session_id, user.id, status_value)

        workspace = Path(rec.workspace).resolve()
        workspace.mkdir(parents=True, exist_ok=True)
        llm = build_llm(
            rec.llm_mode, rec.model, rec.base_url, allow_missing_key=True
        )
        loop = build_loop(workspace, session_id, llm)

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
        attach_persist(runtime)
        persist_runtime(runtime)
        sessions[session_id] = runtime
        return runtime

    def get_runtime(session_id: str, user: UserRecord) -> SessionRuntime:
        runtime = sessions.get(session_id)
        if runtime is not None:
            if runtime.user_id != user.id:
                raise HTTPException(status_code=404, detail="session not found")
            return runtime
        return hydrate_runtime(session_id, user)

    def wrap_runner(runtime: SessionRuntime, runner: RunnerFn) -> RunnerFn:
        async def _wrapped() -> str:
            try:
                return await runner()
            finally:
                persist_runtime(runtime)

        return _wrapped

    @app.get("/api/llm/defaults")
    def llm_defaults(user: UserRecord = Depends(require_user)) -> dict[str, str]:
        _ = user
        return {
            "base_url": cfg.llm.base_url,
            "model": cfg.llm.model,
        }

    @app.post("/api/auth/register")
    def auth_register(body: AuthBody) -> dict[str, str]:
        try:
            user = store.create_user(body.username, body.password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        token = store.issue_token(user.id)
        return {"token": token, "username": user.username}

    @app.post("/api/auth/login")
    def auth_login(body: AuthBody) -> dict[str, str]:
        user = store.verify_user(body.username, body.password)
        if user is None:
            raise HTTPException(status_code=401, detail="用户名或密码错误")
        token = store.issue_token(user.id)
        return {"token": token, "username": user.username}

    @app.post("/api/auth/logout")
    def auth_logout(
        authorization: str | None = Header(default=None),
    ) -> dict[str, bool]:
        token = _parse_bearer(authorization)
        if token:
            store.revoke_token(token)
        return {"ok": True}

    @app.get("/api/auth/me")
    def auth_me(user: UserRecord = Depends(require_user)) -> dict[str, str]:
        return {"id": user.id, "username": user.username}

    @app.get("/api/version")
    def api_version() -> dict[str, str]:
        return {"version": "2026-08-13-cred-v3", "service": "safecode-harness"}

    @app.get("/api/credentials/status")
    def credentials_status(
        user: UserRecord = Depends(require_user),
    ) -> dict[str, bool]:
        _ = user
        # Never raise: UI must always get a boolean status.
        try:
            key = (os.environ.get("SAFECODE_API_KEY") or "").strip()
            if key:
                return {"configured": True}
        except Exception:
            pass
        try:
            return {"configured": bool(creds.get_key())}
        except Exception:
            return {"configured": False}

    @app.post("/api/credentials")
    def credentials_set(
        body: CredentialBody,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, bool]:
        _ = user
        try:
            creds.set_key(body.api_key)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"保存凭据失败: {exc}") from exc
        return {"configured": True}

    @app.delete("/api/credentials")
    def credentials_clear(
        user: UserRecord = Depends(require_user),
    ) -> dict[str, bool]:
        _ = user
        try:
            creds.clear()
        except Exception:
            pass
        return {"configured": False}

    def _normalize_workspace_root(raw: str) -> Path:
        root = Path(raw).expanduser().resolve()
        if not root.exists():
            raise HTTPException(status_code=400, detail=f"workspace not found: {root}")
        if not root.is_dir():
            raise HTTPException(status_code=400, detail=f"workspace is not a directory: {root}")
        return root

    def _resolve_workspace(
        session_id: str | None,
        user: UserRecord | None,
        workspace_override: str | None = None,
    ) -> Path:
        if session_id:
            if user is None:
                raise HTTPException(status_code=401, detail="未登录或令牌无效")
            runtime = get_runtime(session_id, user)
            return Path(runtime.session.workspace).resolve()
        if cfg.mode == "demo":
            return _normalize_workspace_root(cfg.workspace)
        raw = (workspace_override or cfg.workspace).strip()
        if not raw:
            raw = cfg.workspace
        return _normalize_workspace_root(raw)

    @app.post("/api/sessions")
    async def create_session(
        body: CreateSessionBody,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        if cfg.mode == "demo":
            workspace = _normalize_workspace_root(cfg.workspace)
        else:
            workspace = _normalize_workspace_root(body.workspace or cfg.workspace)
        workspace.mkdir(parents=True, exist_ok=True)
        session_id = str(uuid.uuid4())
        title = make_session_title(body.task)
        session = Session(
            id=session_id,
            task=body.task,
            workspace=str(workspace),
            mode=cfg.mode,
            title=title,
            status=SessionStatus.RUNNING,
        )

        if body.use_real_llm:
            used_model = (body.model or cfg.llm.model).strip() or cfg.llm.model
            used_base = (body.base_url or cfg.llm.base_url).rstrip("/")
            llm = build_llm("real", used_model, used_base)
            llm_mode = "real"
        else:
            llm = MockLLM(
                [
                    ToolCall(Action(id="d1", tool="list_dir", args={"path": "."})),
                    FinalText("demo complete (mock)"),
                ]
            )
            llm_mode = "mock"
            used_model = "mock"
            used_base = ""

        loop = build_loop(workspace, session_id, llm)

        async def _runner() -> str:
            try:
                result = await loop.run(body.task)
                if result == "cancelled" or loop._cancel_requested:
                    session.status = SessionStatus.CANCELLED
                else:
                    session.status = SessionStatus.DONE
                return result
            except asyncio.CancelledError:
                session.status = SessionStatus.CANCELLED
                loop._emitter.emit(
                    "cancelled", {"turn": loop._current_turn, "reason": "user_paused"}
                )
                raise
            except Exception as exc:
                session.status = SessionStatus.FAILED
                loop._emitter.emit("error", {"reason": str(exc)})
                raise

        runtime = SessionRuntime(
            session,
            loop,
            llm_mode,
            user_id=user.id,
            model=used_model,
            base_url=used_base,
        )
        attach_persist(runtime)
        persist_runtime(runtime)
        runtime.queue_runner(wrap_runner(runtime, _runner))
        sessions[session_id] = runtime
        return {
            "id": session_id,
            "title": title,
            "status": session.status.value,
            "llm_mode": llm_mode,
            "model": used_model,
            "base_url": used_base,
        }

    @app.delete("/api/sessions/{session_id}")
    async def delete_session(
        session_id: str,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        runtime = sessions.get(session_id)
        if runtime is not None:
            if runtime.user_id != user.id:
                raise HTTPException(status_code=404, detail="session not found")
            runtime.loop.request_cancel()
            if runtime.task_handle and not runtime.task_handle.done():
                runtime.task_handle.cancel()
            sessions.pop(session_id, None)
        elif store.get_session(session_id, user.id) is None:
            raise HTTPException(status_code=404, detail="session not found")
        store.delete_session(session_id, user.id)
        return {"id": session_id, "deleted": True}

    @app.post("/api/sessions/{session_id}/messages")
    async def follow_up(
        session_id: str,
        body: FollowUpBody,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        runtime = get_runtime(session_id, user)
        if runtime.is_busy() or runtime._runner is not None:
            raise HTTPException(status_code=409, detail="会话仍在运行，请稍后再追问")
        status = runtime.session.status
        if status not in {
            SessionStatus.DONE,
            SessionStatus.FAILED,
            SessionStatus.CANCELLED,
        }:
            raise HTTPException(
                status_code=409,
                detail="仅在任务完成/失败/暂停后可继续追问；新对话请点「新建任务」",
            )
        message = body.message.strip()
        if not message:
            raise HTTPException(status_code=400, detail="message must not be empty")

        session = runtime.session

        async def _runner() -> str:
            try:
                result = await runtime.loop.continue_turn(message)
                if result == "cancelled" or runtime.loop._cancel_requested:
                    session.status = SessionStatus.CANCELLED
                else:
                    session.status = SessionStatus.DONE
                return result
            except asyncio.CancelledError:
                session.status = SessionStatus.CANCELLED
                runtime.loop._emitter.emit(
                    "cancelled",
                    {
                        "turn": runtime.loop._current_turn,
                        "reason": "user_paused",
                    },
                )
                raise
            except Exception as exc:
                session.status = SessionStatus.FAILED
                runtime.loop._emitter.emit("error", {"reason": str(exc)})
                raise

        session.status = SessionStatus.RUNNING
        persist_runtime(runtime)
        runtime.queue_runner(wrap_runner(runtime, _runner))
        return {
            "id": session_id,
            "title": session.title,
            "status": session.status.value,
        }

    @app.post("/api/sessions/{session_id}/cancel")
    async def cancel_session(
        session_id: str,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        runtime = get_runtime(session_id, user)
        runtime.loop.request_cancel()
        if runtime.task_handle and not runtime.task_handle.done():
            runtime.task_handle.cancel()
        runtime.session.status = SessionStatus.CANCELLED
        persist_runtime(runtime)
        return {"id": session_id, "status": SessionStatus.CANCELLED.value}

    @app.post("/api/sessions/{session_id}/regenerate")
    async def regenerate_session(
        session_id: str,
        body: RegenerateBody,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        runtime = get_runtime(session_id, user)
        if runtime.is_busy() or runtime._runner is not None:
            raise HTTPException(status_code=409, detail="会话仍在运行，请先暂停")
        status = runtime.session.status
        if status not in {
            SessionStatus.DONE,
            SessionStatus.FAILED,
            SessionStatus.CANCELLED,
        }:
            raise HTTPException(status_code=409, detail="仅在回合结束后可重新输出")
        turn = body.turn if body.turn is not None else runtime.loop.last_turn()
        if turn is None:
            raise HTTPException(status_code=400, detail="没有可重新输出的问题")
        try:
            prompt = runtime.loop.prepare_regenerate(turn, body.restore_files)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        session = runtime.session
        persist_runtime(runtime)

        async def _runner() -> str:
            try:
                result = await runtime.loop.continue_turn(prompt)
                if result == "cancelled" or runtime.loop._cancel_requested:
                    session.status = SessionStatus.CANCELLED
                else:
                    session.status = SessionStatus.DONE
                return result
            except asyncio.CancelledError:
                session.status = SessionStatus.CANCELLED
                runtime.loop._emitter.emit(
                    "cancelled",
                    {
                        "turn": runtime.loop._current_turn,
                        "reason": "user_paused",
                    },
                )
                raise
            except Exception as exc:
                session.status = SessionStatus.FAILED
                runtime.loop._emitter.emit("error", {"reason": str(exc)})
                raise

        session.status = SessionStatus.RUNNING
        persist_runtime(runtime)
        runtime.queue_runner(wrap_runner(runtime, _runner))
        return {
            "id": session_id,
            "turn": turn,
            "restore_files": body.restore_files,
            "status": session.status.value,
            "event_count": len(runtime.loop.events),
        }

    @app.get("/api/sessions")
    def list_sessions(
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        items = []
        for rec in store.list_sessions(user.id):
            runtime = sessions.get(rec.id)
            if runtime is not None and runtime.user_id == user.id:
                status = _effective_status(runtime)
                event_count = len(runtime.loop.events)
                title = runtime.session.title or make_session_title(runtime.session.task)
                task = runtime.session.task
                llm_mode = runtime.llm_mode
                created_at = runtime.session.created_at.isoformat()
            else:
                status = rec.status
                if status in {
                    SessionStatus.RUNNING.value,
                    SessionStatus.WAITING_HITL.value,
                }:
                    # Stale in-flight rows from a previous process.
                    status = SessionStatus.CANCELLED.value
                event_count = rec.event_count
                title = rec.title or make_session_title(rec.task)
                task = rec.task
                llm_mode = rec.llm_mode
                created_at = rec.created_at
            items.append(
                {
                    "id": rec.id,
                    "title": title,
                    "task": task,
                    "status": status,
                    "llm_mode": llm_mode,
                    "created_at": created_at,
                    "event_count": event_count,
                }
            )
        items.sort(key=lambda x: x["created_at"], reverse=True)
        return {"sessions": items}

    @app.get("/api/sessions/{session_id}/events")
    async def session_events(
        session_id: str,
        since: int = 0,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        runtime = get_runtime(session_id, user)
        await runtime.ensure_started()
        all_events = runtime.loop.events
        since_idx = max(0, min(since, len(all_events)))
        return {
            "session_id": session_id,
            "status": _effective_status(runtime),
            "since": since_idx,
            "events": [_event_dict(e) for e in all_events[since_idx:]],
        }

    @app.get("/api/sessions/{session_id}/events/stream")
    async def session_events_stream(
        session_id: str,
        since: int = 0,
        user: UserRecord = Depends(require_user),
    ) -> StreamingResponse:
        runtime = get_runtime(session_id, user)

        async def generate():
            q = await runtime.loop.emitter.subscribe()
            sent = max(0, since)
            try:
                await runtime.ensure_started()
                while True:
                    events = runtime.loop.events
                    while sent < len(events):
                        yield _sse_event(events[sent])
                        sent += 1
                        await asyncio.sleep(0.03)

                    status = _effective_status(runtime)
                    if status in {
                        SessionStatus.DONE.value,
                        SessionStatus.FAILED.value,
                        SessionStatus.CANCELLED.value,
                    }:
                        yield _sse_status(status)
                        break

                    if status == SessionStatus.WAITING_HITL.value:
                        yield _sse_status(status)

                    try:
                        await asyncio.wait_for(q.get(), timeout=15.0)
                    except asyncio.TimeoutError:
                        yield ": heartbeat\n\n"
                        status = _effective_status(runtime)
                        if status in {
                            SessionStatus.DONE.value,
                            SessionStatus.FAILED.value,
                            SessionStatus.CANCELLED.value,
                        }:
                            yield _sse_status(status)
                            break
            finally:
                runtime.loop.emitter.unsubscribe(q)

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/api/sessions/{session_id}/hitl/{action_id}")
    def hitl_decide(
        session_id: str,
        action_id: str,
        body: HitlBody,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, str]:
        runtime = get_runtime(session_id, user)
        decision = body.decision.lower().strip()
        if decision in {"approve", "approved"}:
            status = HITLStatus.APPROVED
        elif decision in {"reject", "rejected"}:
            status = HITLStatus.REJECTED
        else:
            raise HTTPException(status_code=400, detail="decision must be approve|reject")
        runtime.loop.hitl.resolve(action_id, status)
        persist_runtime(runtime)
        return {"action_id": action_id, "status": status.value}

    @app.get("/api/config")
    def api_config(
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        _ = user
        ws = _normalize_workspace_root(cfg.workspace)
        cwd = Path.cwd().resolve()
        editable = cfg.mode != "demo"
        roots: list[dict[str, str]] = []
        if editable:
            seen: set[str] = set()
            for label, candidate in (
                ("当前配置", ws),
                ("服务启动目录", cwd),
                ("用户目录", Path.home()),
            ):
                try:
                    resolved = Path(candidate).expanduser().resolve()
                except OSError:
                    continue
                key = str(resolved)
                if key in seen or not resolved.is_dir():
                    continue
                seen.add(key)
                roots.append({"label": label, "path": key})
        return {
            "mode": cfg.mode,
            "workspace": str(ws),
            "workspace_editable": editable,
            "server_cwd": str(cwd),
            "suggested_roots": roots,
        }

    @app.get("/api/workspace")
    def workspace_info(
        session_id: str | None = None,
        workspace: str | None = None,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        root = _resolve_workspace(session_id, user, workspace)
        return {"root": str(root), "session_id": session_id, "mode": cfg.mode}

    @app.get("/api/workspace/list")
    def workspace_list(
        path: str = ".",
        session_id: str | None = None,
        workspace: str | None = None,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        root = _resolve_workspace(session_id, user, workspace)
        try:
            target = resolve_in_workspace(root, path)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"path not found: {path}")
        try:
            target.resolve().relative_to(root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="path escapes workspace") from exc
        if not target.is_dir():
            raise HTTPException(status_code=400, detail="not a directory")
        entries = []
        for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            rel = child.relative_to(root).as_posix()
            entries.append(
                {
                    "name": child.name,
                    "path": rel,
                    "type": "dir" if child.is_dir() else "file",
                    "size": child.stat().st_size if child.is_file() else None,
                }
            )
        rel_path = "." if target.resolve() == root else target.relative_to(root).as_posix()
        parent = None
        if rel_path != ".":
            parent_path = Path(rel_path).parent
            parent = "." if str(parent_path) == "." else parent_path.as_posix()
        return {
            "root": str(root),
            "path": rel_path,
            "parent": parent,
            "entries": entries,
        }

    @app.get("/api/workspace/file")
    def workspace_file(
        path: str,
        session_id: str | None = None,
        workspace: str | None = None,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        root = _resolve_workspace(session_id, user, workspace)
        try:
            target = resolve_in_workspace(root, path)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail=f"file not found: {path}")
        try:
            target.resolve().relative_to(root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="path escapes workspace") from exc
        if target.stat().st_size > 512_000:
            raise HTTPException(status_code=400, detail="file too large to preview (>512KB)")
        try:
            content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=400, detail="binary file cannot be previewed")
        return {
            "path": target.relative_to(root).as_posix(),
            "content": content,
            "size": target.stat().st_size,
        }

    @app.post("/api/workspace/shell")
    def workspace_shell(
        body: ShellBody,
        user: UserRecord = Depends(require_user),
    ) -> dict[str, Any]:
        root = _resolve_workspace(body.session_id, user, body.workspace)
        command = body.command.strip()
        if not command:
            raise HTTPException(status_code=400, detail="command must not be empty")
        guard = Guardrail(
            GuardRules(
                deny_patterns=list(cfg.guardrails.deny_patterns),
                ask_patterns=[],
            )
        )
        action = Action(id="ui-shell", tool="run_shell", args={"command": command})
        fence = WorkspaceFence(root)
        if fence.check(action) is not None:
            raise HTTPException(status_code=400, detail="command blocked by workspace fence")
        verdict = guard.classify(action)
        if verdict.kind.value == "deny":
            raise HTTPException(status_code=400, detail=f"blocked: {verdict.reason}")
        output = shell_tools.run_shell(root, command)
        return {"command": command, "output": output, "cwd": str(root)}

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(
                WEB_DIR / "index.html",
                headers={"Cache-Control": "no-store, max-age=0"},
            )

    return app
