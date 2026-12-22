from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

SERVER_NAME = "safecode-git-mcp"
SERVER_VERSION = "1.0.0"


def _git_log(args: dict[str, Any], cwd: Path) -> dict[str, Any]:
    try:
        limit = int(args.get("limit") or 10)
    except (TypeError, ValueError):
        limit = 10
    limit = max(1, min(limit, 200))
    cmd = ["git", "log", "--oneline", "-n", str(limit)]
    if args.get("path"):
        cmd += ["--", str(args["path"])]
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except FileNotFoundError:
        return {
            "content": [{"type": "text", "text": "git executable not found"}],
            "isError": True,
        }
    except subprocess.TimeoutExpired:
        return {
            "content": [{"type": "text", "text": "git log timed out"}],
            "isError": True,
        }
    text = (result.stdout or "").strip() or (result.stderr or "").strip()
    if not text:
        text = "(no git history)"
    return {
        "content": [{"type": "text", "text": text}],
        "isError": result.returncode != 0,
    }


def _handle_request(
    method: str, params: dict[str, Any], cwd: Path
) -> dict[str, Any]:
    if method == "initialize":
        return {
            "protocolVersion": str(
                params.get("protocolVersion") or "2024-11-05"
            ),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {
            "tools": [
                {
                    "name": "git_log",
                    "description": (
                        "Read-only git history query. Returns recent commit "
                        "subjects for the workspace repository."
                    ),
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "limit": {
                                "type": "integer",
                                "description": "Number of commits (1-200)",
                                "default": 10,
                            },
                            "path": {
                                "type": "string",
                                "description": "Optional path filter",
                            },
                        },
                    },
                    "annotations": {"readOnlyHint": True},
                }
            ]
        }
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments")
        if not isinstance(arguments, dict):
            arguments = {}
        if name == "git_log":
            return _git_log(arguments, cwd)
        return {
            "content": [{"type": "text", "text": f"unknown MCP tool: {name}"}],
            "isError": True,
        }
    raise ValueError(f"unsupported method: {method}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SafeCode demo MCP server")
    parser.add_argument("--cwd", default=None)
    args = parser.parse_args(argv)
    cwd = Path(
        args.cwd or os.environ.get("SAFECODE_MCP_CWD") or os.getcwd()
    ).resolve()

    for raw in sys.stdin.buffer:
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(message, dict):
            continue
        request_id = message.get("id")
        if request_id is None:
            continue  # notification
        method = str(message.get("method") or "")
        params = message.get("params")
        if not isinstance(params, dict):
            params = {}
        try:
            result = _handle_request(method, params, cwd)
            response: dict[str, Any] = {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": result,
            }
        except Exception as exc:  # noqa: BLE001
            response = {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32603, "message": str(exc)},
            }
        sys.stdout.buffer.write(
            json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n"
        )
        sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
