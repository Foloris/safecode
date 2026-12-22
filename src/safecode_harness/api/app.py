from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from safecode_harness.api.deps import (
    AppState,
    _resolve_data_dir,
    make_session_title,
)
from safecode_harness.api.routes_auth import router as auth_router
from safecode_harness.api.routes_hitl import router as hitl_router
from safecode_harness.api.routes_sessions import router as sessions_router
from safecode_harness.api.routes_workspace import router as workspace_router
from safecode_harness.config import AppConfig, load_config

WEB_DIR = Path(__file__).resolve().parents[3] / "web"

__all__ = ["create_app", "make_session_title", "WEB_DIR"]


def create_app(config: AppConfig | None = None) -> FastAPI:
    cfg = config or load_config()
    data_dir = _resolve_data_dir(cfg)
    state = AppState(cfg, data_dir)

    app = FastAPI(title="SafeCode Harness")
    app.state.app_state = state
    app.state.config = cfg
    app.state.creds = state.creds
    app.state.sessions = state.sessions
    app.state.store = state.store

    app.include_router(auth_router)
    app.include_router(sessions_router)
    app.include_router(hitl_router)
    app.include_router(workspace_router)

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(
                WEB_DIR / "index.html",
                headers={"Cache-Control": "no-store, max-age=0"},
            )

    return app
