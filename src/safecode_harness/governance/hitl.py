from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from safecode_harness.models import HITLDecision, HITLStatus


class HITLStateMachine:
    def __init__(self, timeout_sec: float = 300.0) -> None:
        self.timeout_sec = timeout_sec
        self._events: dict[str, asyncio.Event] = {}
        self._decisions: dict[str, HITLDecision] = {}

    async def request(self, action_id: str) -> HITLDecision:
        if action_id not in self._events:
            self._events[action_id] = asyncio.Event()
            self._decisions[action_id] = HITLDecision(action_id, HITLStatus.PENDING)
        try:
            await asyncio.wait_for(
                self._events[action_id].wait(), timeout=self.timeout_sec
            )
        except asyncio.TimeoutError:
            self._decisions[action_id] = HITLDecision(
                action_id, HITLStatus.TIMEOUT, datetime.now(timezone.utc)
            )
        return self._decisions[action_id]

    def resolve(self, action_id: str, status: HITLStatus) -> None:
        if status not in {HITLStatus.APPROVED, HITLStatus.REJECTED}:
            raise ValueError("resolve only accepts approved|rejected")
        current = self._decisions.get(action_id)
        if current and current.status != HITLStatus.PENDING:
            return
        self._decisions[action_id] = HITLDecision(
            action_id, status, datetime.now(timezone.utc)
        )
        self._events.setdefault(action_id, asyncio.Event()).set()
