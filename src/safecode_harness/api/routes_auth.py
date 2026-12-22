from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException

from safecode_harness.api.deps import (
    AppState,
    AuthBody,
    CredentialBody,
    _parse_bearer,
    get_state,
    require_user,
)
from safecode_harness.persist.store import UserRecord

router = APIRouter()


@router.get("/api/llm/defaults")
def llm_defaults(
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, str]:
    _ = user
    return {
        "base_url": state.cfg.llm.base_url,
        "model": state.cfg.llm.model,
    }


@router.post("/api/auth/register")
def auth_register(
    body: AuthBody,
    state: AppState = Depends(get_state),
) -> dict[str, str]:
    try:
        user = state.store.create_user(body.username, body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    token = state.store.issue_token(user.id)
    return {"token": token, "username": user.username}


@router.post("/api/auth/login")
def auth_login(
    body: AuthBody,
    state: AppState = Depends(get_state),
) -> dict[str, str]:
    user = state.store.verify_user(body.username, body.password)
    if user is None:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = state.store.issue_token(user.id)
    return {"token": token, "username": user.username}


@router.post("/api/auth/logout")
def auth_logout(
    state: AppState = Depends(get_state),
    authorization: str | None = Header(default=None),
) -> dict[str, bool]:
    token = _parse_bearer(authorization)
    if token:
        state.store.revoke_token(token)
    return {"ok": True}


@router.get("/api/auth/me")
def auth_me(user: UserRecord = Depends(require_user)) -> dict[str, str]:
    return {"id": user.id, "username": user.username}


@router.get("/api/version")
def api_version() -> dict[str, str]:
    return {"version": "2026-08-13-cred-v3", "service": "safecode-harness"}


@router.get("/api/credentials/status")
def credentials_status(
    state: AppState = Depends(get_state),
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
        return {"configured": bool(state.creds.get_key())}
    except Exception:
        return {"configured": False}


@router.post("/api/credentials")
def credentials_set(
    body: CredentialBody,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, bool]:
    _ = user
    try:
        state.creds.set_key(body.api_key)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"保存凭据失败: {exc}") from exc
    return {"configured": True}


@router.delete("/api/credentials")
def credentials_clear(
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, bool]:
    _ = user
    try:
        state.creds.clear()
    except Exception:
        pass
    return {"configured": False}


@router.get("/api/config")
def api_config(
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    _ = user
    cfg = state.cfg
    ws = state.normalize_workspace_root(cfg.workspace)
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
