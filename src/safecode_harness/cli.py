from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

import uvicorn

from safecode_harness.api.app import create_app
from safecode_harness.config import load_config
from safecode_harness.credentials.keyring_store import KeyringCredentials


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="safecode", description="SafeCode Harness CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    cred = sub.add_parser("cred", help="Manage API credentials")
    cred_sub = cred.add_subparsers(dest="cred_cmd", required=True)
    cred_sub.add_parser("status")
    cred_sub.add_parser("set")
    cred_sub.add_parser("clear")

    serve = sub.add_parser("serve", help="Start WebUI/API server")
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--config", default=None)

    run = sub.add_parser("run", help="Run a one-shot task (mock/demo oriented)")
    run.add_argument("task")
    run.add_argument("--workspace", default=None)
    run.add_argument("--config", default=None)

    args = parser.parse_args(argv)

    if args.command == "cred":
        store = KeyringCredentials()
        if args.cred_cmd == "status":
            configured = store.status()["configured"]
            print("configured" if configured else "not configured")
            return 0
        if args.cred_cmd == "set":
            secret = getpass.getpass("API key: ")
            store.set_key(secret)
            print("saved")
            return 0
        if args.cred_cmd == "clear":
            store.clear()
            print("cleared")
            return 0

    if args.command == "serve":
        cfg = load_config(args.config) if args.config else load_config(
            Path("safecode.default.yaml") if Path("safecode.default.yaml").exists() else None
        )
        app = create_app(cfg)
        uvicorn.run(app, host=args.host, port=args.port)
        return 0

    if args.command == "run":
        import asyncio

        from safecode_harness.governance.fence import WorkspaceFence
        from safecode_harness.governance.guardrail import Guardrail, GuardRules
        from safecode_harness.governance.hitl import HITLStateMachine
        from safecode_harness.llm.mock import MockLLM
        from safecode_harness.llm.port import FinalText
        from safecode_harness.loop import AgentLoop
        from safecode_harness.tools.router import ToolRouter

        cfg = load_config(args.config) if args.config else load_config(
            Path("safecode.default.yaml") if Path("safecode.default.yaml").exists() else None
        )
        workspace = Path(args.workspace or cfg.workspace).resolve()
        loop = AgentLoop(
            workspace=workspace,
            llm=MockLLM([FinalText("done")]),
            tools=ToolRouter(workspace),
            fence=WorkspaceFence(workspace),
            guardrail=Guardrail(
                GuardRules(
                    deny_patterns=list(cfg.guardrails.deny_patterns),
                    ask_patterns=list(cfg.guardrails.ask_patterns),
                )
            ),
            hitl=HITLStateMachine(timeout_sec=cfg.hitl.timeout_sec),
            max_steps=cfg.max_steps,
        )
        print(asyncio.run(loop.run(args.task)))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
