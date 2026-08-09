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
        timeout_sec: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(timeout_sec, connect=15.0)
        )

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
        url = f"{self.base_url}/chat/completions"
        try:
            resp = self._client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"LLM 请求超时（{self.base_url}，model={self.model}）。"
                "上游网关过慢或不可达；可稍后重试，或先用 Mock 模式验证 harness。"
            ) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code if exc.response is not None else "?"
            raise RuntimeError(
                f"LLM HTTP {status}（{self.base_url}，model={self.model}）：{exc}"
            ) from exc
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"LLM 网络错误（{self.base_url}，model={self.model}）：{exc}"
            ) from exc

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
