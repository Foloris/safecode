import asyncio
import os
import re
import subprocess
import sys
from pathlib import Path

import keyring
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend

from safecode_harness.api.app import create_app
from safecode_harness.api.deps import AppState, _resolve_data_dir
from safecode_harness.config import (
    AppConfig,
    ExecutionConfig,
    GuardConfig,
    HITLConfig,
    LLMConfig,
    MCPConfig,
)
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail, GuardRules
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.llm.mock import MockLLM
from safecode_harness.llm.port import FinalText, ToolCall
from safecode_harness.loop import AgentLoop
from safecode_harness.models import Action
from safecode_harness.tools.mcp_client import MCPClient, register_mcp_tools
from safecode_harness.tools.registry import ToolDefinition, ToolRegistry
from safecode_harness.tools.router import ToolRouter


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        self._d: dict[tuple[str, str], str] = {}

    def set_password(self, s: str, u: str, p: str) -> None:
        self._d[(s, u)] = p

    def get_password(self, s: str, u: str) -> str | None:
        return self._d.get((s, u))

    def delete_password(self, s: str, u: str) -> None:
        self._d.pop((s, u), None)


def _demo_config(tmp_path: Path, **overrides) -> AppConfig:
    return AppConfig(
        mode="demo",
        workspace=str(tmp_path),
        data_dir=str(tmp_path / "safecode-data"),
        llm=LLMConfig(provider="mock"),
        hitl=HITLConfig(timeout_sec=1.0),
        guardrails=GuardConfig(deny_patterns=[], ask_patterns=[]),
        max_steps=5,
        **overrides,
    )


def test_stream_endpoint_emits_ids_and_resumes_from_last_event_id(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    created = client.post(
        "/api/sessions",
        json={"task": "stream with ids", "workspace": str(tmp_path)},
    )
    assert created.status_code == 200, created.text
    sid = created.json()["id"]

    with client.stream("GET", f"/api/sessions/{sid}/stream?since=0") as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        body = "".join(resp.iter_text())
    assert "event: event" in body
    assert "event: status" in body
    ids = [int(m) for m in re.findall(r"^id: (\d+)$", body, flags=re.M)]
    assert ids == sorted(ids)
    assert ids[:3] == list(range(len(ids[:3])))
    assert "user_message" in body

    last_id = ids[-1]
    with client.stream(
        "GET",
        f"/api/sessions/{sid}/stream",
        headers={"Last-Event-ID": str(last_id)},
    ) as resp2:
        assert resp2.status_code == 200
        body2 = "".join(resp2.iter_text())
    assert "event: status" in body2
    assert "user_message" not in body2
    assert "id: " not in body2

    # Resume from event 0 should skip event 0 but replay later events.
    with client.stream(
        "GET",
        f"/api/sessions/{sid}/stream",
        headers={"Last-Event-ID": "0"},
    ) as resp3:
        body3 = "".join(resp3.iter_text())
    ids3 = [int(m) for m in re.findall(r"^id: (\d+)$", body3, flags=re.M)]
    assert ids3
    assert 0 not in ids3
    assert ids3 == sorted(ids3)


def test_execution_slot_limits_global_and_per_user(tmp_path):
    cfg = _demo_config(
        tmp_path, max_concurrent_runs=4, max_concurrent_per_user=1
    )
    state = AppState(cfg, _resolve_data_dir(cfg))

    async def run():
        active = {"u1": 0, "u2": 0}
        peak = {"u1": 0, "u2": 0}
        global_active = 0
        global_peak = 0

        async def worker(user: str):
            nonlocal global_active, global_peak
            async with state.execution_slot(user):
                active[user] += 1
                peak[user] = max(peak[user], active[user])
                global_active += 1
                global_peak = max(global_peak, global_active)
                await asyncio.sleep(0.05)
                active[user] -= 1
                global_active -= 1

        await asyncio.gather(
            worker("u1"), worker("u1"), worker("u2"), return_exceptions=True
        )
        assert peak["u1"] == 1
        assert peak["u2"] == 1
        assert global_peak == 2
        assert active == {"u1": 0, "u2": 0}

    asyncio.run(run())


def test_execution_slot_global_cap(tmp_path):
    cfg = _demo_config(
        tmp_path, max_concurrent_runs=1, max_concurrent_per_user=5
    )
    state = AppState(cfg, _resolve_data_dir(cfg))

    async def run():
        active = 0
        peak = 0

        async def worker(user: str):
            nonlocal active, peak
            async with state.execution_slot(user):
                active += 1
                peak = max(peak, active)
                await asyncio.sleep(0.03)
                active -= 1

        await asyncio.gather(worker("u1"), worker("u2"), worker("u2"))
        assert peak == 1

    asyncio.run(run())


def test_tool_registry_declarative_and_loop_uses_registered_specs(tmp_path):
    router = ToolRouter(tmp_path, execution=ExecutionConfig(timeout_sec=1.0))
    assert router.risk_of("read_file") == "read"
    assert router.risk_of("write_file") == "write"
    assert router.risk_of("run_shell") == "exec"

    router.register_tool(
        ToolDefinition(
            name="echo_tool",
            description="Echo text back",
            parameters={
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
            risk="read",
            handler=lambda a: f"echo:{a.args['text']}",
            required_args=("text",),
            source="test",
        )
    )
    assert router.risk_of("echo_tool") == "read"
    assert "echo_tool" in [s.name for s in router.specs()]
    missing = router.execute(Action("m1", "echo_tool", {}))
    assert missing.startswith("error:") and "missing" in missing

    seen_specs: list[list[str]] = []

    class CapturingLLM:
        def __init__(self) -> None:
            self._step = 0

        def complete(self, messages, tools):
            seen_specs.append([t.name for t in tools])
            self._step += 1
            if self._step == 1:
                return ToolCall(Action("c1", "echo_tool", {"text": "hi"}))
            return FinalText("done")

    loop = AgentLoop(
        workspace=tmp_path,
        llm=CapturingLLM(),
        tools=router,
        fence=WorkspaceFence(tmp_path),
        guardrail=Guardrail(GuardRules(deny_patterns=[], ask_patterns=[])),
        hitl=HITLStateMachine(timeout_sec=0.1),
        max_steps=5,
    )
    asyncio.run(loop.run("use echo tool"))
    assert seen_specs and "echo_tool" in seen_specs[0]
    results = [e.payload.get("result") for e in loop.events if e.type == "tool_result"]
    assert results == ["echo:hi"]


def _mcp_env() -> dict[str, str]:
    import safecode_harness

    env = os.environ.copy()
    src_dir = str(Path(safecode_harness.__file__).resolve().parents[1])
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        src_dir + os.pathsep + existing if existing else src_dir
    )
    return env


def test_mcp_demo_server_client_and_readonly_registration(tmp_path):
    # Create a small git repo so git_log can return real history when git exists.
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, capture_output=True)
    (tmp_path / "hello.py").write_text("print('hi')\n", encoding="utf-8")
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "add", "."],
        cwd=tmp_path,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "init"],
        cwd=tmp_path,
        capture_output=True,
    )

    client = MCPClient(
        [sys.executable, "-m", "safecode_harness.tools.mcp_demo_server"],
        cwd=tmp_path,
        env=_mcp_env(),
    )
    try:
        client.initialize()
        assert client.initialized
        assert client.server_info.get("name")
        tools = client.list_tools()
        assert any(t.get("name") == "git_log" for t in tools)

        registry = ToolRegistry()
        registered = register_mcp_tools(registry, client, read_only_only=True)
        assert "git_log" in registered
        definition = registry.get("git_log")
        assert definition is not None
        assert definition.risk == "read"
        assert definition.source.startswith("mcp:")
        out = registry.execute(Action("g1", "git_log", {"limit": 5}))
        assert isinstance(out, str) and out
    finally:
        client.close()


def test_app_state_registers_mcp_tool_when_enabled(tmp_path):
    cfg = _demo_config(
        tmp_path,
        mcp=MCPConfig(enabled=True, read_only=True),
    )
    state = AppState(cfg, _resolve_data_dir(cfg))
    router = state.build_tool_router(tmp_path)
    try:
        assert "git_log" in router.registry.names()
        assert router.risk_of("git_log") == "read"
        assert "git_log" in [s.name for s in router.specs()]
    finally:
        router.close()
