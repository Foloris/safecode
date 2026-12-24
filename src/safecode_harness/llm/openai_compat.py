from __future__ import annotations

import ast
import json
import os
import re
import time
import uuid
from typing import Any

import httpx

from safecode_harness.llm.port import FinalText, Message, ToolCall, ToolSpec
from safecode_harness.models import Action

_PSEUDO_TOOL_CALL = re.compile(
    r"^tool_call\s+([A-Za-z_][\w]*)\s+(.+)$",
    re.DOTALL,
)


def _extract_usage(data: dict[str, Any]) -> dict[str, int] | None:
    raw = data.get("usage")
    if not isinstance(raw, dict):
        return None
    usage: dict[str, int] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = raw.get(key)
        if value is None:
            continue
        try:
            usage[key] = int(value)
        except (TypeError, ValueError):
            continue
    return usage or None


def parse_pseudo_tool_call(content: str) -> ToolCall | None:
    """Recover ToolCall when the model imitates history text instead of tool_calls."""
    text = (content or "").strip()
    if not text.startswith("tool_call "):
        return None
    m = _PSEUDO_TOOL_CALL.match(text)
    if not m:
        return None
    name, raw_args = m.group(1), m.group(2).strip()
    args: dict[str, Any]
    try:
        parsed = ast.literal_eval(raw_args)
        if not isinstance(parsed, dict):
            return None
        args = parsed
    except (SyntaxError, ValueError):
        try:
            parsed = json.loads(raw_args)
        except json.JSONDecodeError:
            return None
        if not isinstance(parsed, dict):
            return None
        args = parsed
    return ToolCall(Action(id=str(uuid.uuid4()), tool=name, args=args))


class OpenAICompatLLM:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        client: httpx.Client | None = None,
        timeout_sec: float = 300.0,
        max_retries: int = 1,
        trust_env: bool | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_sec = float(timeout_sec)
        self.max_retries = max(0, int(max_retries))
        if trust_env is None:
            trust_env = os.getenv("SAFECODE_LLM_TRUST_ENV", "1").strip() != "0"
        self._trust_env = bool(trust_env)
        self._owns_client = client is None
        self._client = client or httpx.Client(
            trust_env=self._trust_env,
            timeout=httpx.Timeout(
                self.timeout_sec,
                connect=min(30.0, self.timeout_sec),
                read=self.timeout_sec,
                write=min(60.0, self.timeout_sec),
                pool=min(30.0, self.timeout_sec),
            ),
        )

    def _to_api_messages(self, messages: list[Message]) -> list[dict[str, Any]]:
        api_messages: list[dict[str, Any]] = []
        for m in messages:
            if m.role == "tool":
                item: dict[str, Any] = {
                    "role": "tool",
                    "content": m.content,
                }
                if m.tool_call_id:
                    item["tool_call_id"] = m.tool_call_id
                else:
                    # Legacy plain tool rows — keep usable for older transcripts.
                    item = {"role": "user", "content": f"[tool_result]\n{m.content}"}
                api_messages.append(item)
                continue

            if m.role == "assistant" and m.tool_calls:
                api_messages.append(
                    {
                        "role": "assistant",
                        "content": m.content or None,
                        "tool_calls": m.tool_calls,
                    }
                )
                continue

            # Legacy assistant rows written as "tool_call name {...}"
            if m.role == "assistant" and m.content.startswith("tool_call "):
                pseudo = parse_pseudo_tool_call(m.content)
                if pseudo is not None:
                    api_messages.append(
                        {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": pseudo.action.id,
                                    "type": "function",
                                    "function": {
                                        "name": pseudo.action.tool,
                                        "arguments": json.dumps(
                                            pseudo.action.args, ensure_ascii=False
                                        ),
                                    },
                                }
                            ],
                        }
                    )
                    continue
                api_messages.append({"role": "assistant", "content": m.content})
                continue

            api_messages.append({"role": m.role, "content": m.content})
        return api_messages

    def complete(self, messages: list[Message], tools: list[ToolSpec]) -> FinalText | ToolCall:
        api_messages = self._to_api_messages(messages)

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
        attempts = 1 + self.max_retries
        resp: httpx.Response | None = None
        for attempt in range(attempts):
            try:
                resp = self._client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                break
            except httpx.TimeoutException as exc:
                if attempt + 1 >= attempts:
                    raise RuntimeError(
                        f"LLM 请求超时（{self.base_url}，model={self.model}，"
                        f"timeout={self.timeout_sec:.0f}s，retried={attempt}）。"
                        "上游网关过慢或不可达；可在 safecode.default.yaml 增大 "
                        "llm.timeout_sec，或设置环境变量 SAFECODE_LLM_TIMEOUT_SEC；"
                        "也可稍后重试，或先用 Mock 模式验证 harness。"
                    ) from exc
                continue
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                if status == 429 and attempt + 1 < attempts:
                    time.sleep(min(2.0 * (attempt + 1), 8.0))
                    continue
                if status == 429:
                    raise RuntimeError(
                        f"LLM 请求过于频繁（HTTP 429，{self.base_url}，model={self.model}）。"
                        "上游网关限流：请等待 1–2 分钟后重试，或取消勾选「使用真实大模型」改用 Mock；"
                        "若持续出现，可能是课程 API 配额用尽或共享网关拥堵。"
                    ) from exc
                raise RuntimeError(
                    f"LLM HTTP {status}（{self.base_url}，model={self.model}）：{exc}"
                ) from exc
            except (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ReadError) as exc:
                if attempt + 1 < attempts:
                    time.sleep(0.4)
                    continue
                detail = str(exc)
                hint = ""
                if "UNEXPECTED_EOF_WHILE_READING" in detail:
                    hint = (
                        "；提示：检测到 TLS 异常断连，如本机开启了代理请为该域名设置直连"
                        "或设置环境变量 SAFECODE_LLM_TRUST_ENV=0"
                    )
                raise RuntimeError(
                    f"LLM 网络错误（{self.base_url}，model={self.model}）：{exc}{hint}"
                ) from exc
            except httpx.HTTPError as exc:
                raise RuntimeError(
                    f"LLM 网络错误（{self.base_url}，model={self.model}）：{exc}"
                ) from exc

        if resp is None:
            raise RuntimeError(
                f"LLM 请求失败（{self.base_url}，model={self.model}）：无响应"
            )

        data = resp.json()
        usage = _extract_usage(data)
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
            return ToolCall(Action(id=action_id, tool=name, args=args), usage=usage)

        content = str(choice.get("content") or "")
        # Some models echo our old transcript format as plain text.
        pseudo = parse_pseudo_tool_call(content)
        if pseudo is not None:
            return ToolCall(pseudo.action, usage=usage)
        return FinalText(content=content, usage=usage)
