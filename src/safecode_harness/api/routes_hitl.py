from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from safecode_harness.api.deps import (
    AppState,
    HitlBody,
    get_state,
    require_user,
)
from safecode_harness.models import HITLStatus
from safecode_harness.persist.store import UserRecord

router = APIRouter()


@router.get("/api/sessions/{session_id}/hitl")
def hitl_list(
    session_id: str,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, Any]:
    state.get_runtime(session_id, user)
    return {
        "session_id": session_id,
        "decisions": state.store.list_hitl_decisions(session_id),
    }


@router.post("/api/sessions/{session_id}/hitl/{action_id}")
def hitl_decide(
    session_id: str,
    action_id: str,
    body: HitlBody,
    state: AppState = Depends(get_state),
    user: UserRecord = Depends(require_user),
) -> dict[str, str]:
    runtime = state.get_runtime(session_id, user)
    decision = body.decision.lower().strip()
    if decision in {"approve", "approved"}:
        status = HITLStatus.APPROVED
    elif decision in {"reject", "rejected"}:
        status = HITLStatus.REJECTED
    else:
        raise HTTPException(status_code=400, detail="decision must be approve|reject")
    known = action_id in runtime.loop.hitl._decisions
    resolved = runtime.loop.hitl.resolve(
        action_id, status, decided_by=user.username
    )
    if not resolved:
        if not known:
            raise HTTPException(status_code=404, detail="hitl action not found")
        raise HTTPException(status_code=409, detail="hitl action already decided")
    state.persist_runtime(runtime)
    return {"action_id": action_id, "status": status.value}
