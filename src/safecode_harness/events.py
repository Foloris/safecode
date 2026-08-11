from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime

from safecode_harness.models import Event

EmitListener = Callable[[Event], None]


class EventEmitter:
    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.events: list[Event] = []
        self._waiters: list[asyncio.Queue[Event]] = []
        self._listeners: list[EmitListener] = []

    def add_listener(self, listener: EmitListener) -> None:
        self._listeners.append(listener)

    def load_events(self, events: list[Event]) -> None:
        """Replace the in-memory log in place (used when hydrating from disk)."""
        self.events.clear()
        self.events.extend(events)

    def emit(
        self,
        type: str,
        payload: dict,
        *,
        ts: datetime | None = None,
        notify: bool = True,
    ) -> Event:
        kwargs: dict = {
            "session_id": self.session_id,
            "type": type,
            "payload": payload,
        }
        if ts is not None:
            kwargs["ts"] = ts
        event = Event(**kwargs)
        self.events.append(event)
        if notify:
            for q in self._waiters:
                q.put_nowait(event)
            for listener in self._listeners:
                listener(event)
        return event

    async def subscribe(self) -> asyncio.Queue[Event]:
        q: asyncio.Queue[Event] = asyncio.Queue()
        self._waiters.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[Event]) -> None:
        try:
            self._waiters.remove(q)
        except ValueError:
            pass
