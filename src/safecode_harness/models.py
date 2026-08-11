from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class VerdictKind(str, Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class HITLStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    TIMEOUT = "timeout"


class SessionStatus(str, Enum):
    RUNNING = "running"
    WAITING_HITL = "waiting_hitl"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class Action:
    id: str
    tool: str
    args: dict[str, Any]


@dataclass
class Verdict:
    kind: VerdictKind
    reason: str
    rule_id: str | None = None


@dataclass
class HITLDecision:
    action_id: str
    status: HITLStatus
    decided_at: datetime | None = None


@dataclass
class Event:
    session_id: str
    type: str
    payload: dict[str, Any]
    ts: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class Session:
    id: str
    task: str
    workspace: str
    mode: str
    title: str = ""
    status: SessionStatus = SessionStatus.RUNNING
    step: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class MemoryRecord:
    id: str
    kind: str
    text: str
    tags: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
