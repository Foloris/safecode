from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from safecode_harness.models import Action


@dataclass
class FinalText:
    content: str


@dataclass
class ToolCall:
    action: Action


LLMResult = FinalText | ToolCall


@dataclass
class Message:
    role: str
    content: str


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


class LLMPort(Protocol):
    def complete(self, messages: list[Message], tools: list[ToolSpec]) -> LLMResult: ...
