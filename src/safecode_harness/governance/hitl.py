from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from safecode_harness.models import HITLDecision, HITLStatus

OnPending = Callable[[str, str | None, dict[str, Any] | None], None]
OnDecision = Callable[[str, HITLStatus, str, datetime | None], None]


class HITLStateMachine:
    def __init__(
        self,
        timeout_sec: float = 300.0,
        *,
        on_pending: OnPending | None = None,
        on_decision: OnDecision | None = None,
    ) -> None:
        self.timeout_sec = timeout_sec
        self._events: dict[str, asyncio.Event] = {}
        self._decisions: dict[str, HITLDecision] = {}
        self._on_pending = on_pending
        self._on_decision = on_decision

    def mark_pending(
        self,
        action_id: str,
        tool: str | None = None,
        args: dict[str, Any] | None = None,
    ) -> None:
        """Register a pending approval and notify the persistence hook."""
        if action_id in self._decisions:
            return
        self._decisions[action_id] = HITLDecision(action_id, HITLStatus.PENDING)
        if self._on_pending is not None:
            self._on_pending(action_id, tool, args)

    async def request(
        self,
        action_id: str,
        *,
        tool: str | None = None,
        args: dict[str, Any] | None = None,
    ) -> HITLDecision:
        if action_id not in self._events:
            self._events[action_id] = asyncio.Event()
        if action_id not in self._decisions:
            self.mark_pending(action_id, tool, args)
        try:
            await asyncio.wait_for(
                self._events[action_id].wait(), timeout=self.timeout_sec
            )
        except asyncio.TimeoutError:
            decided_at = datetime.now(timezone.utc)
            self._decisions[action_id] = HITLDecision(
                action_id, HITLStatus.TIMEOUT, decided_at
            )
            self._notify_decision(action_id, HITLStatus.TIMEOUT, "", decided_at)
        return self._decisions[action_id]

    def resolve(
        self, action_id: str, status: HITLStatus, decided_by: str = ""
    ) -> bool:
        if status not in {HITLStatus.APPROVED, HITLStatus.REJECTED}:
            raise ValueError("resolve only accepts approved|rejected")
        current = self._decisions.get(action_id)
        if current is None or current.status != HITLStatus.PENDING:
            return False
        decided_at = datetime.now(timezone.utc)
        self._decisions[action_id] = HITLDecision(action_id, status, decided_at)
        self._events.setdefault(action_id, asyncio.Event()).set()
        self._notify_decision(action_id, status, decided_by, decided_at)
        return True

    def _notify_decision(
        self,
        action_id: str,
        status: HITLStatus,
        decided_by: str,
        decided_at: datetime | None,
    ) -> None:
        if self._on_decision is not None:
            self._on_decision(action_id, status, decided_by, decided_at)
