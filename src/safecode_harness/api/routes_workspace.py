from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from safecode_harness.api.deps import (
    AppState,
    ShellBody,
    get_state,
    require_user,
)
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail, GuardRules
from safecode_harness.models import Action
from safecode_harness.persist.store import UserRecord
from safecode_harness.tools import shell as shell_tools
from safecode_harness.tools.paths import resolve_in_workspace

router = APIRouter()


@router.get("/api/workspace")
def workspace_info(
    session_id: str | None = None,
    workspace: str | None = None,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    root = state.resolve_workspace(session_id, user, workspace)
    return {"root": str(root), "session_id": session_id, "mode": state.cfg.mode}


@router.get("/api/workspace/list")
def workspace_list(
    path: str = ".",
    session_id: str | None = None,
    workspace: str | None = None,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    root = state.resolve_workspace(session_id, user, workspace)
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


@router.get("/api/workspace/file")
def workspace_file(
    path: str,
    session_id: str | None = None,
    workspace: str | None = None,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    root = state.resolve_workspace(session_id, user, workspace)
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


@router.post("/api/workspace/shell")
def workspace_shell(
    body: ShellBody,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    cfg = state.cfg
    root = state.resolve_workspace(body.session_id, user, body.workspace)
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
