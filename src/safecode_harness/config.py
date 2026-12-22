from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import os
import yaml


@dataclass
class LLMConfig:
    provider: str = "mock"
    base_url: str = "https://njusehub.info/v1"
    model: str = "deepseek-v4-flash"
    timeout_sec: float = 300.0


@dataclass
class HITLConfig:
    timeout_sec: float = 300.0


@dataclass
class GuardConfig:
    deny_patterns: list[str] = field(default_factory=list)
    ask_patterns: list[str] = field(default_factory=list)


@dataclass
class MCPConfig:
    enabled: bool = False
    server_command: list[str] = field(default_factory=list)
    read_only: bool = True


@dataclass
class ExecutionConfig:
    backend: str = "host"  # "host" | "docker"
    timeout_sec: float = 30.0
    max_output_bytes: int = 16384
    docker_image: str = "python:3.12-slim"
    docker_memory: str = "512m"
    docker_cpus: str = "1.0"


@dataclass
class AppConfig:
    mode: str = "local"
    workspace: str = "."
    data_dir: str = ""
    llm: LLMConfig = field(default_factory=LLMConfig)
    hitl: HITLConfig = field(default_factory=HITLConfig)
    guardrails: GuardConfig = field(default_factory=GuardConfig)
    execution: ExecutionConfig = field(default_factory=ExecutionConfig)
    mcp: MCPConfig = field(default_factory=MCPConfig)
    max_concurrent_runs: int = 4
    max_concurrent_per_user: int = 2
    test_command: str = "pytest -q"
    max_steps: int = 0  # 0 = unlimited


def load_config(path: str | Path | None = None) -> AppConfig:
    data: dict[str, Any] = {}
    if path is not None:
        p = Path(path)
        if p.exists():
            loaded = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            if not isinstance(loaded, dict):
                raise ValueError(f"config root must be a mapping: {path}")
            data = loaded

    llm_raw = data.get("llm") or {}
    hitl_raw = data.get("hitl") or {}
    guard_raw = data.get("guardrails") or {}
    exec_raw = data.get("execution") or {}
    mcp_raw = data.get("mcp") or {}
    conc_raw = data.get("concurrency") or {}
    raw_cmd = mcp_raw.get("command") or mcp_raw.get("server_command") or []
    if isinstance(raw_cmd, str):
        mcp_command = raw_cmd.split()
    elif isinstance(raw_cmd, list):
        mcp_command = [str(part) for part in raw_cmd]
    else:
        mcp_command = []

    cfg = AppConfig(
        mode=str(data.get("mode", "local")),
        workspace=str(data.get("workspace", ".")),
        data_dir=str(data.get("data_dir") or ""),
        llm=LLMConfig(
            provider=str(llm_raw.get("provider", "mock")),
            base_url=str(llm_raw.get("base_url", "https://njusehub.info/v1")),
            model=str(llm_raw.get("model", "deepseek-v4-flash")),
            timeout_sec=float(llm_raw.get("timeout_sec", 300.0)),
        ),
        hitl=HITLConfig(timeout_sec=float(hitl_raw.get("timeout_sec", 300.0))),
        guardrails=GuardConfig(
            deny_patterns=list(guard_raw.get("deny_patterns") or []),
            ask_patterns=list(guard_raw.get("ask_patterns") or []),
        ),
        execution=ExecutionConfig(
            backend=str(exec_raw.get("backend", "host")),
            timeout_sec=float(exec_raw.get("timeout_sec", 30.0)),
            max_output_bytes=int(exec_raw.get("max_output_bytes", 16384)),
            docker_image=str(exec_raw.get("docker_image", "python:3.12-slim")),
            docker_memory=str(exec_raw.get("docker_memory", "512m")),
            docker_cpus=str(exec_raw.get("docker_cpus", "1.0")),
        ),
        mcp=MCPConfig(
            enabled=bool(mcp_raw.get("enabled", False)),
            server_command=mcp_command,
            read_only=bool(mcp_raw.get("read_only", True)),
        ),
        max_concurrent_runs=max(
            1,
            int(
                conc_raw.get(
                    "max_global",
                    conc_raw.get(
                        "max_concurrent_runs",
                        data.get("max_concurrent_runs", 4),
                    ),
                )
            ),
        ),
        max_concurrent_per_user=max(
            1,
            int(
                conc_raw.get(
                    "max_per_user",
                    conc_raw.get(
                        "max_concurrent_per_user",
                        data.get("max_concurrent_per_user", 2),
                    ),
                )
            ),
        ),
        test_command=str(data.get("test_command", "pytest -q")),
        max_steps=int(data.get("max_steps", 0)),
    )

    mode_env = os.environ.get("MODE")
    if mode_env:
        cfg.mode = mode_env
    timeout_env = os.environ.get("SAFECODE_LLM_TIMEOUT_SEC")
    if timeout_env:
        try:
            cfg.llm.timeout_sec = float(timeout_env)
        except ValueError:
            pass
    data_dir_env = os.environ.get("SAFECODE_DATA_DIR")
    if data_dir_env:
        cfg.data_dir = data_dir_env
    workspace_env = os.environ.get("WORKSPACE")
    if workspace_env:
        cfg.workspace = workspace_env
    return cfg
