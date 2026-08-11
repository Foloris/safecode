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
class AppConfig:
    mode: str = "local"
    workspace: str = "."
    data_dir: str = ""
    llm: LLMConfig = field(default_factory=LLMConfig)
    hitl: HITLConfig = field(default_factory=HITLConfig)
    guardrails: GuardConfig = field(default_factory=GuardConfig)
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
    return cfg
