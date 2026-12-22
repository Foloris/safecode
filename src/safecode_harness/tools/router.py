from __future__ import annotations

from pathlib import Path
from typing import Any

from safecode_harness.config import ExecutionConfig
from safecode_harness.llm.port import ToolSpec
from safecode_harness.models import Action
from safecode_harness.tools.registry import (
    ToolDefinition,
    ToolRegistry,
    build_default_registry,
)


class ToolRouter:
    def __init__(
        self,
        root: Path,
        execution: ExecutionConfig | None = None,
        *,
        registry: ToolRegistry | None = None,
        mcp_client: Any = None,
    ) -> None:
        self.root = root.resolve()
        self.execution = execution or ExecutionConfig()
        self.registry = registry or build_default_registry(
            self.root, self.execution
        )
        self.mcp_client = mcp_client

    def execute(self, action: Action) -> str:
        return self.registry.execute(action)

    def specs(self) -> list[ToolSpec]:
        return self.registry.specs()

    def risk_of(self, name: str) -> str | None:
        return self.registry.risk_of(name)

    def register_tool(self, definition: ToolDefinition) -> None:
        self.registry.register(definition)

    def close(self) -> None:
        client = self.mcp_client
        if client is not None and hasattr(client, "close"):
            try:
                client.close()
            except Exception:
                pass
        self.mcp_client = None
