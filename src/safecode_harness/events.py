from __future__ import annotations

from safecode_harness.models import Event


class EventEmitter:
    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.events: list[Event] = []

    def emit(self, type: str, payload: dict) -> None:
        self.events.append(
            Event(session_id=self.session_id, type=type, payload=payload)
        )
