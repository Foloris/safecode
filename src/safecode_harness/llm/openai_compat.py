from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

from safecode_harness.llm.port import FinalText, Message, ToolCall, ToolSpec
from safecode_harness.models import Action


class OpenAICompatLLM:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self._client = client or httpx.Client(timeout=60.0)

    def complete(self, messages: list[Message], tools: list[ToolSpec]) -> FinalText | ToolCall:
        api_messages: list[dict[str, Any]] = []
        for m in messages:
            if m.role == "tool":
                api_messages.append(
                    {"role": "user", "content": f"[tool_result]\n{m.content}"}
                )
            elif m.role == "assistant" and m.content.startswith("tool_call "):
                api_messages.append({"role": "assistant", "content": m.content})
            else:
                api_messages.append({"role": m.role, "content": m.content})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": api_messages,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
            payload["tool_choice"] = "auto"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        resp = self._client.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        choice = data["choices"][0]["message"]
        tool_calls = choice.get("tool_calls") or []
        if tool_calls:
            tc = tool_calls[0]
            fn = tc.get("function") or {}
            name = fn.get("name") or "unknown"
            raw_args = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError:
                args = {}
            action_id = str(tc.get("id") or uuid.uuid4())
            return ToolCall(Action(id=action_id, tool=name, args=args))
        return FinalText(content=str(choice.get("content") or ""))
