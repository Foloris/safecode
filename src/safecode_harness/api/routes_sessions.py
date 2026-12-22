from __future__ import annotations

import asyncio
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse

from safecode_harness.api.deps import (
    AppState,
    CreateSessionBody,
    FollowUpBody,
    RegenerateBody,
    SessionRuntime,
    _effective_status,
    _event_dict,
    _sse_event,
    _sse_event_with_id,
    _sse_status,
    get_state,
    make_session_title,
    require_user,
)
from safecode_harness.llm.mock import MockLLM
from safecode_harness.llm.port import FinalText, ToolCall
from safecode_harness.models import Action, Session, SessionStatus
from safecode_harness.persist.store import UserRecord

router = APIRouter()


@router.post("/api/sessions")
async def create_session(
    body: CreateSessionBody,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    cfg = state.cfg
    if cfg.mode == "demo":
        workspace = state.normalize_workspace_root(cfg.workspace)
    else:
        workspace = state.normalize_workspace_root(body.workspace or cfg.workspace)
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
        llm = state.build_llm("real", used_model, used_base)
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

    loop = state.build_loop(workspace, session_id, llm)

    async def _runner() -> str:
        try:
            async with state.execution_slot(user.id):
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
    state.attach_persist(runtime)
    state.persist_runtime(runtime)
    runtime.queue_runner(state.wrap_runner(runtime, _runner))
    state.sessions[session_id] = runtime
    return {
        "id": session_id,
        "title": title,
        "status": session.status.value,
        "llm_mode": llm_mode,
        "model": used_model,
        "base_url": used_base,
    }


@router.delete("/api/sessions/{session_id}")
async def delete_session(
    session_id: str,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    runtime = state.sessions.get(session_id)
    if runtime is not None:
        if runtime.user_id != user.id:
            raise HTTPException(status_code=404, detail="session not found")
        runtime.loop.request_cancel()
        if runtime.task_handle and not runtime.task_handle.done():
            runtime.task_handle.cancel()
        close_tools = getattr(runtime.loop.tools, "close", None)
        if callable(close_tools):
            close_tools()
        state.sessions.pop(session_id, None)
    elif state.store.get_session(session_id, user.id) is None:
        raise HTTPException(status_code=404, detail="session not found")
    state.store.delete_session(session_id, user.id)
    return {"id": session_id, "deleted": True}


@router.post("/api/sessions/{session_id}/messages")
async def follow_up(
    session_id: str,
    body: FollowUpBody,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    runtime = state.get_runtime(session_id, user)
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
            async with state.execution_slot(runtime.user_id or user.id):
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
    state.persist_runtime(runtime)
    runtime.queue_runner(state.wrap_runner(runtime, _runner))
    return {
        "id": session_id,
        "title": session.title,
        "status": session.status.value,
    }


@router.post("/api/sessions/{session_id}/cancel")
async def cancel_session(
    session_id: str,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    runtime = state.get_runtime(session_id, user)
    runtime.loop.request_cancel()
    if runtime.task_handle and not runtime.task_handle.done():
        runtime.task_handle.cancel()
    runtime.session.status = SessionStatus.CANCELLED
    state.persist_runtime(runtime)
    return {"id": session_id, "status": SessionStatus.CANCELLED.value}


@router.post("/api/sessions/{session_id}/regenerate")
async def regenerate_session(
    session_id: str,
    body: RegenerateBody,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    runtime = state.get_runtime(session_id, user)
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
    state.persist_runtime(runtime)

    async def _runner() -> str:
        try:
            async with state.execution_slot(runtime.user_id or user.id):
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
    state.persist_runtime(runtime)
    runtime.queue_runner(state.wrap_runner(runtime, _runner))
    return {
        "id": session_id,
        "turn": turn,
        "restore_files": body.restore_files,
        "status": session.status.value,
        "event_count": len(runtime.loop.events),
    }


@router.get("/api/sessions")
def list_sessions(
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    items = []
    for rec in state.store.list_sessions(user.id):
        runtime = state.sessions.get(rec.id)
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


@router.get("/api/sessions/{session_id}/events")
async def session_events(
    session_id: str,
    since: int = 0,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    runtime = state.get_runtime(session_id, user)
    await runtime.ensure_started()
    all_events = runtime.loop.events
    since_idx = max(0, min(since, len(all_events)))
    return {
        "session_id": session_id,
        "status": _effective_status(runtime),
        "since": since_idx,
        "events": [_event_dict(e) for e in all_events[since_idx:]],
    }


async def _runtime_event_stream(
    runtime: SessionRuntime,
    start: int,
    *,
    with_ids: bool,
):
    q = await runtime.loop.emitter.subscribe()
    sent = max(0, start)
    try:
        await runtime.ensure_started()
        while True:
            events = runtime.loop.events
            while sent < len(events):
                if with_ids:
                    yield _sse_event_with_id(sent, events[sent])
                else:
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


def _sse_headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }


@router.get("/api/sessions/{session_id}/events/stream")
async def session_events_stream(
    session_id: str,
    since: int = 0,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> StreamingResponse:
    runtime = state.get_runtime(session_id, user)
    return StreamingResponse(
        _runtime_event_stream(runtime, since, with_ids=False),
        media_type="text/event-stream",
        headers=_sse_headers(),
    )


@router.get("/api/sessions/{session_id}/stream")
async def session_stream(
    session_id: str,
    since: int = 0,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> StreamingResponse:
    runtime = state.get_runtime(session_id, user)
    start = max(0, since)
    if last_event_id is not None:
        raw = str(last_event_id).strip()
        if raw:
            try:
                start = max(0, int(raw) + 1)
            except ValueError:
                pass
    return StreamingResponse(
        _runtime_event_stream(runtime, start, with_ids=True),
        media_type="text/event-stream",
        headers=_sse_headers(),
    )
