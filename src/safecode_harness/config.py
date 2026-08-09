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
    timeout_sec: float = 120.0


@dataclass
class HITLConfig:
    timeout_sec: float = 300.0


@dataclass
class GuardConfig:
    deny_patterns: list[str] = field(default_factory=list)
    ask_patterns: list[str] = field(default_factory=list)


@dataclass
class AppConfig:
    mode: str = "local"
    workspace: str = "."
    llm: LLMConfig = field(default_factory=LLMConfig)
    hitl: HITLConfig = field(default_factory=HITLConfig)
    guardrails: GuardConfig = field(default_factory=GuardConfig)
    test_command: str = "pytest -q"
    max_steps: int = 30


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

    cfg = AppConfig(
        mode=str(data.get("mode", "local")),
        workspace=str(data.get("workspace", ".")),
        llm=LLMConfig(
            provider=str(llm_raw.get("provider", "mock")),
            base_url=str(llm_raw.get("base_url", "https://njusehub.info/v1")),
            model=str(llm_raw.get("model", "deepseek-v4-flash")),
            timeout_sec=float(llm_raw.get("timeout_sec", 120.0)),
        ),
        hitl=HITLConfig(timeout_sec=float(hitl_raw.get("timeout_sec", 300.0))),
        guardrails=GuardConfig(
            deny_patterns=list(guard_raw.get("deny_patterns") or []),
            ask_patterns=list(guard_raw.get("ask_patterns") or []),
        ),
        test_command=str(data.get("test_command", "pytest -q")),
        max_steps=int(data.get("max_steps", 30)),
    )

    mode_env = os.environ.get("MODE")
    if mode_env:
        cfg.mode = mode_env
    return cfg
