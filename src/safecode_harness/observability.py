from __future__ import annotations

import json
from dataclasses import dataclass, fields
from typing import Any

from safecode_harness.llm.port import Message


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x2E80 <= code <= 0x9FFF
        or 0xAC00 <= code <= 0xD7AF
        or 0xF900 <= code <= 0xFAFF
        or 0xFF00 <= code <= 0xFFEF
    )


def estimate_tokens(text: str) -> int:
    """Deterministic token estimate based on UTF-8/ASCII and CJK character counts.

    CJK characters are counted as 1 token each; other characters as ~4 chars/token.
    """
    if not text:
        return 0
    cjk = 0
    other = 0
    for ch in text:
        if _is_cjk(ch):
            cjk += 1
        else:
            other += 1
    return cjk + (other + 3) // 4


def estimate_message_tokens(message: Message) -> int:
    tokens = estimate_tokens(message.role) + estimate_tokens(message.content or "")
    if message.tool_calls:
        try:
            serialized = json.dumps(message.tool_calls, ensure_ascii=False)
        except (TypeError, ValueError):
            serialized = str(message.tool_calls)
        tokens += estimate_tokens(serialized)
    if message.tool_call_id:
        tokens += estimate_tokens(message.tool_call_id)
    return tokens


def estimate_messages_tokens(messages: list[Message]) -> int:
    return sum(estimate_message_tokens(m) for m in messages)


@dataclass
class RunMetrics:
    steps: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    llm_latency_ms: float = 0.0
    tool_latency_ms: float = 0.0
    guardrail_denies: int = 0
    guardrail_asks: int = 0
    compressed_messages: int = 0
    tokens_saved: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "steps": self.steps,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "llm_latency_ms": round(self.llm_latency_ms, 3),
            "tool_latency_ms": round(self.tool_latency_ms, 3),
            "guardrail_denies": self.guardrail_denies,
            "guardrail_asks": self.guardrail_asks,
            "compressed_messages": self.compressed_messages,
            "tokens_saved": self.tokens_saved,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "RunMetrics":
        metrics = cls()
        if not isinstance(data, dict):
            return metrics
        for f in fields(cls):
            if f.name not in data:
                continue
            value = data[f.name]
            try:
                if f.type in ("float", float):
                    setattr(metrics, f.name, float(value))
                else:
                    setattr(metrics, f.name, int(value))
            except (TypeError, ValueError):
                continue
        return metrics
