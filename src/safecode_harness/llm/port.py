from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from safecode_harness.models import Action


@dataclass
class FinalText:
    content: str
    usage: dict[str, int] | None = None


@dataclass
class ToolCall:
    action: Action
    usage: dict[str, int] | None = None


LLMResult = FinalText | ToolCall


@dataclass
class Message:
    role: str
    content: str
    tool_call_id: str | None = None
    tool_calls: list[dict[str, Any]] | None = None


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


class LLMPort(Protocol):
    def complete(self, messages: list[Message], tools: list[ToolSpec]) -> LLMResult: ...
