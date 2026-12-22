"""Tool implementations, declarative registry, and MCP adapter."""

from __future__ import annotations

_LAZY_EXPORTS = {
    "ToolDefinition": ("safecode_harness.tools.registry", "ToolDefinition"),
    "ToolRegistry": ("safecode_harness.tools.registry", "ToolRegistry"),
    "build_default_registry": (
        "safecode_harness.tools.registry",
        "build_default_registry",
    ),
    "ToolRouter": ("safecode_harness.tools.router", "ToolRouter"),
    "MCPClient": ("safecode_harness.tools.mcp_client", "MCPClient"),
    "MCPError": ("safecode_harness.tools.mcp_client", "MCPError"),
    "register_mcp_tools": (
        "safecode_harness.tools.mcp_client",
        "register_mcp_tools",
    ),
}


def __getattr__(name: str):
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr = target
    module = __import__(module_name, fromlist=[attr])
    return getattr(module, attr)


__all__ = list(_LAZY_EXPORTS)
