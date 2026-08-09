from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from safecode_harness.config import AppConfig, load_config
from safecode_harness.credentials.keyring_store import KeyringCredentials
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail, GuardRules
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.llm.mock import MockLLM
from safecode_harness.llm.openai_compat import OpenAICompatLLM
from safecode_harness.llm.port import FinalText, LLMPort, ToolCall
from safecode_harness.loop import AgentLoop
from safecode_harness.models import Action, HITLStatus, Session, SessionStatus
from safecode_harness.tools.router import ToolRouter

WEB_DIR = Path(__file__).resolve().parents[3] / "web"


class CreateSessionBody(BaseModel):
    task: str
    workspace: str | None = None
    use_real_llm: bool = False
    model: str | None = None
    base_url: str | None = None


class CredentialBody(BaseModel):
    api_key: str = Field(min_length=1)


class HitlBody(BaseModel):
    decision: str


class SessionRuntime:
    def __init__(
        self, session: Session, loop: AgentLoop, task_handle: asyncio.Task[str]
    ) -> None:
        self.session = session
        self.loop = loop
        self.task_handle = task_handle


def create_app(config: AppConfig | None = None) -> FastAPI:
    cfg = config or load_config()
    creds = KeyringCredentials()
    sessions: dict[str, SessionRuntime] = {}

    app = FastAPI(title="SafeCode Harness")
    app.state.config = cfg
    app.state.creds = creds
    app.state.sessions = sessions

    @app.get("/api/llm/defaults")
    def llm_defaults() -> dict[str, str]:
        return {
            "base_url": cfg.llm.base_url,
            "model": cfg.llm.model,
        }

    @app.get("/api/credentials/status")
    def credentials_status() -> dict[str, bool]:
        return creds.status()

    @app.post("/api/credentials")
    def credentials_set(body: CredentialBody) -> dict[str, bool]:
        creds.set_key(body.api_key)
        return {"configured": True}

    @app.delete("/api/credentials")
    def credentials_clear() -> dict[str, bool]:
        creds.clear()
        return {"configured": False}

    @app.post("/api/sessions")
    async def create_session(body: CreateSessionBody) -> dict[str, Any]:
        workspace = Path(body.workspace or cfg.workspace).resolve()
        workspace.mkdir(parents=True, exist_ok=True)
        session_id = str(uuid.uuid4())
        session = Session(
            id=session_id,
            task=body.task,
            workspace=str(workspace),
            mode=cfg.mode,
            status=SessionStatus.RUNNING,
        )

        llm: LLMPort
        llm_mode: str
        if body.use_real_llm:
            api_key = creds.get_key()
            if not api_key:
                raise HTTPException(
                    status_code=400,
                    detail="真实 LLM 需要先配置 API Key（页面凭据区或 safecode cred set）",
                )
            llm = OpenAICompatLLM(
                base_url=(body.base_url or cfg.llm.base_url).rstrip("/"),
                api_key=api_key,
                model=(body.model or cfg.llm.model).strip() or cfg.llm.model,
                timeout_sec=cfg.llm.timeout_sec,
            )
            llm_mode = "real"
            used_model = (body.model or cfg.llm.model).strip() or cfg.llm.model
            used_base = (body.base_url or cfg.llm.base_url).rstrip("/")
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

        hitl = HITLStateMachine(timeout_sec=cfg.hitl.timeout_sec)
        loop = AgentLoop(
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
            hitl=hitl,
            max_steps=cfg.max_steps,
            session_id=session_id,
        )

        async def _runner() -> str:
            try:
                result = await loop.run(body.task)
                session.status = SessionStatus.DONE
                return result
            except Exception as exc:
                session.status = SessionStatus.FAILED
                loop._emitter.emit("error", {"reason": str(exc)})
                raise

        handle = asyncio.create_task(_runner())
        sessions[session_id] = SessionRuntime(session, loop, handle)
        return {
            "id": session_id,
            "status": session.status.value,
            "llm_mode": llm_mode,
            "model": used_model,
            "base_url": used_base,
        }

    @app.get("/api/sessions/{session_id}/events")
    def session_events(session_id: str) -> dict[str, Any]:
        runtime = sessions.get(session_id)
        if runtime is None:
            raise HTTPException(status_code=404, detail="session not found")
        return {
            "session_id": session_id,
            "status": runtime.session.status.value,
            "events": [
                {
                    "type": e.type,
                    "payload": e.payload,
                    "ts": e.ts.isoformat(),
                }
                for e in runtime.loop.events
            ],
        }

    @app.post("/api/sessions/{session_id}/hitl/{action_id}")
    def hitl_decide(session_id: str, action_id: str, body: HitlBody) -> dict[str, str]:
        runtime = sessions.get(session_id)
        if runtime is None:
            raise HTTPException(status_code=404, detail="session not found")
        decision = body.decision.lower().strip()
        if decision in {"approve", "approved"}:
            status = HITLStatus.APPROVED
        elif decision in {"reject", "rejected"}:
            status = HITLStatus.REJECTED
        else:
            raise HTTPException(status_code=400, detail="decision must be approve|reject")
        runtime.loop.hitl.resolve(action_id, status)
        return {"action_id": action_id, "status": status.value}

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(WEB_DIR / "index.html")

    return app
