from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from safecode_harness.models import Action
from safecode_harness.tools.registry import ToolDefinition, ToolRegistry


class MCPError(RuntimeError):
    pass


class StdioMCPTransport:
    """Newline-delimited JSON-RPC transport over stdio (MCP stdio transport)."""

    def __init__(
        self,
        command: list[str],
        *,
        cwd: str | Path | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        if not command:
            raise ValueError("MCP stdio command must not be empty")
        self.command = [str(part) for part in command]
        self.cwd = str(cwd) if cwd is not None else None
        self.env = env
        self._proc: subprocess.Popen[bytes] | None = None
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._reader: threading.Thread | None = None
        self._write_lock = threading.Lock()

    def start(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        self._proc = subprocess.Popen(
            self.command,
            cwd=self.cwd,
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()

    def _pump(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        stdout = self._proc.stdout
        try:
            while True:
                line = stdout.readline()
                if not line:
                    break
                stripped = line.strip()
                if not stripped:
                    continue
                if stripped.lower().startswith(b"content-length:"):
                    try:
                        length = int(stripped.split(b":", 1)[1].strip())
                    except (IndexError, ValueError):
                        continue
                    while True:
                        header = stdout.readline()
                        if not header or not header.strip():
                            break
                    body = stdout.read(length)
                    if body:
                        self._queue.put(body.decode("utf-8", errors="replace"))
                else:
                    self._queue.put(stripped.decode("utf-8", errors="replace"))
        finally:
            self._queue.put(None)

    def send(self, message: dict[str, Any]) -> None:
        self.start()
        assert self._proc is not None and self._proc.stdin is not None
        payload = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
        with self._write_lock:
            self._proc.stdin.write(payload)
            self._proc.stdin.flush()

    def recv(self, timeout_sec: float) -> str:
        try:
            item = self._queue.get(timeout=max(0.01, timeout_sec))
        except queue.Empty as exc:
            raise MCPError("MCP server response timed out") from exc
        if item is None:
            stderr = ""
            if self._proc is not None and self._proc.stderr is not None:
                try:
                    stderr = self._proc.stderr.read().decode("utf-8", errors="replace")
                except Exception:
                    stderr = ""
            raise MCPError(f"MCP server closed the connection: {stderr[:500]}")
        return item

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


class MCPClient:
    """Minimal synchronous MCP client: initialize, tools/list, tools/call."""

    PROTOCOL_VERSION = "2024-11-05"

    def __init__(
        self,
        command: list[str] | None = None,
        *,
        cwd: str | Path | None = None,
        env: dict[str, str] | None = None,
        transport: StdioMCPTransport | None = None,
        timeout_sec: float = 15.0,
        client_name: str = "safecode-harness",
        client_version: str = "0.1.0",
    ) -> None:
        self._transport = transport or StdioMCPTransport(
            command or [], cwd=cwd, env=env
        )
        self.timeout_sec = float(timeout_sec)
        self.client_name = client_name
        self.client_version = client_version
        self._next_id = 0
        self._lock = threading.Lock()
        self.initialized = False
        self.protocol_version = ""
        self.server_info: dict[str, Any] = {}

    def initialize(self) -> dict[str, Any]:
        with self._lock:
            if self.initialized:
                return {
                    "protocolVersion": self.protocol_version,
                    "serverInfo": self.server_info,
                }
            self._transport.start()
            result = self._request(
                "initialize",
                {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {
                        "name": self.client_name,
                        "version": self.client_version,
                    },
                },
            )
            self.protocol_version = str(
                result.get("protocolVersion") or self.PROTOCOL_VERSION
            )
            info = result.get("serverInfo")
            self.server_info = info if isinstance(info, dict) else {}
            self._notify("notifications/initialized", {})
            self.initialized = True
            return result

    def list_tools(self) -> list[dict[str, Any]]:
        with self._lock:
            if not self.initialized:
                self._ensure_initialized_locked()
            result = self._request("tools/list", {})
        tools = result.get("tools") or []
        return [t for t in tools if isinstance(t, dict)]

    def call_tool(
        self, name: str, arguments: dict[str, Any] | None = None
    ) -> str:
        with self._lock:
            if not self.initialized:
                self._ensure_initialized_locked()
            result = self._request(
                "tools/call",
                {"name": name, "arguments": arguments or {}},
            )
        return _format_tool_result(result)

    def close(self) -> None:
        try:
            self._transport.close()
        except Exception:
            pass
        self.initialized = False

    def __enter__(self) -> "MCPClient":
        self.initialize()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _ensure_initialized_locked(self) -> None:
        self._transport.start()
        result = self._request(
            "initialize",
            {
                "protocolVersion": self.PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {
                    "name": self.client_name,
                    "version": self.client_version,
                },
            },
        )
        self.protocol_version = str(
            result.get("protocolVersion") or self.PROTOCOL_VERSION
        )
        info = result.get("serverInfo")
        self.server_info = info if isinstance(info, dict) else {}
        self._notify("notifications/initialized", {})
        self.initialized = True

    def _notify(self, method: str, params: dict[str, Any]) -> None:
        self._transport.send(
            {"jsonrpc": "2.0", "method": method, "params": params}
        )

    def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._next_id += 1
        request_id = self._next_id
        self._transport.send(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": params,
            }
        )
        deadline = time.monotonic() + self.timeout_sec
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise MCPError(f"MCP request timed out: {method}")
            raw = self._transport.recv(remaining)
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(message, dict):
                continue
            if message.get("id") != request_id:
                continue
            if "error" in message:
                error = message.get("error") or {}
                if isinstance(error, dict):
                    raise MCPError(
                        f"MCP error {error.get('code')}: {error.get('message')}"
                    )
                raise MCPError(f"MCP error: {error}")
            result = message.get("result")
            return result if isinstance(result, dict) else {}


def _format_tool_result(result: dict[str, Any]) -> str:
    parts: list[str] = []
    content = result.get("content")
    if isinstance(content, list):
        for item in content:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "text":
                parts.append(str(item.get("text") or ""))
            elif item.get("type") == "resource":
                resource = item.get("resource") or {}
                if isinstance(resource, dict) and resource.get("text"):
                    parts.append(str(resource.get("text")))
    if not parts and result.get("structuredContent") is not None:
        parts.append(
            json.dumps(result.get("structuredContent"), ensure_ascii=False)
        )
    text = "\n".join(parts) if parts else json.dumps(result, ensure_ascii=False)
    if result.get("isError"):
        return f"error: {text}"
    return text


def register_mcp_tools(
    registry: ToolRegistry,
    client: MCPClient,
    *,
    read_only_only: bool = True,
    name_prefix: str = "",
) -> list[str]:
    """Discover MCP tools and register them as read-only (or annotated) tools."""
    if not client.initialized:
        client.initialize()
    registered: list[str] = []
    server_name = str(client.server_info.get("name") or "mcp")
    for tool in client.list_tools():
        raw_name = str(tool.get("name") or "").strip()
        if not raw_name:
            continue
        annotations = tool.get("annotations")
        if not isinstance(annotations, dict):
            annotations = {}
        readonly = annotations.get("readOnlyHint")
        if readonly is None:
            readonly = not bool(annotations.get("destructiveHint"))
        risk = "read" if readonly else "write"
        if read_only_only and risk != "read":
            continue
        schema = tool.get("inputSchema")
        if not isinstance(schema, dict):
            schema = {"type": "object", "properties": {}}
        required = schema.get("required")
        required_args = (
            tuple(str(k) for k in required)
            if isinstance(required, list)
            else ()
        )
        reg_name = f"{name_prefix}{raw_name}"

        def _make_handler(tool_name: str):
            def _handler(action: Action) -> str:
                args = action.args if isinstance(action.args, dict) else {}
                return client.call_tool(tool_name, args)

            return _handler

        registry.register(
            ToolDefinition(
                name=reg_name,
                description=str(tool.get("description") or ""),
                parameters=schema,
                risk=risk,
                handler=_make_handler(raw_name),
                required_args=required_args,
                source=f"mcp:{server_name}",
            )
        )
        registered.append(reg_name)
    return registered
