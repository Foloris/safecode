from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from safecode_harness.config import ExecutionConfig
from safecode_harness.llm.port import ToolSpec
from safecode_harness.models import Action
from safecode_harness.tools import docker_executor, fs, patch, shell, tests_runner

ToolHandler = Callable[[Action], str]

BUILTIN_TOOL_SPECS: list[ToolSpec] = [
    ToolSpec(
        "read_file",
        "Read a text file. path is relative to the workspace root (not the host repo).",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    ),
    ToolSpec(
        "write_file",
        "Create or overwrite a text file. path is relative to the workspace root.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    ),
    ToolSpec(
        "apply_patch",
        "Replace an exact snippet in an existing file. Prefer this over write_file for targeted edits.",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
                "replace_all": {"type": "boolean"},
            },
            "required": ["path", "old_text", "new_text"],
        },
    ),
    ToolSpec(
        "list_dir",
        "List files in a directory. Use path '.' for the workspace root.",
        {
            "type": "object",
            "properties": {"path": {"type": "string"}},
        },
    ),
    ToolSpec(
        "run_shell",
        "Run a shell command with cwd set to the workspace root. "
        "On Windows use cmd syntax: alu.exe not ./alu; gcc -o alu.exe alu.c.",
        {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    ),
    ToolSpec(
        "run_tests",
        "Run the project test command (default pytest)",
        {
            "type": "object",
            "properties": {"command": {"type": "string"}},
        },
    ),
    ToolSpec(
        "grep_search",
        "Search text across workspace files by regex, skipping binaries, noise dirs, and sensitive files.",
        {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
                "path": {"type": "string"},
                "include": {"type": "string"},
                "max_results": {"type": "integer"},
            },
            "required": ["pattern"],
        },
    ),
    ToolSpec(
        "find_files",
        "Find files in the workspace matching a glob pattern (e.g. '*.py').",
        {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
                "path": {"type": "string"},
                "max_results": {"type": "integer"},
            },
        },
    ),
]


@dataclass
class ToolDefinition:
    """Declarative tool metadata: schema, risk level, and execution handler."""

    name: str
    description: str
    parameters: dict[str, Any]
    risk: str = "read"  # "read" | "write" | "exec"
    handler: ToolHandler | None = None
    required_args: tuple[str, ...] = ()
    source: str = "builtin"

    def to_spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.parameters)


class ToolRegistry:
    """Central registry decoupling tool declarations/execution from the agent loop."""

    def __init__(self) -> None:
        self._definitions: dict[str, ToolDefinition] = {}

    def register(self, definition: ToolDefinition) -> None:
        if not definition.name:
            raise ValueError("tool name must not be empty")
        self._definitions[definition.name] = definition

    def unregister(self, name: str) -> None:
        self._definitions.pop(name, None)

    def get(self, name: str) -> ToolDefinition | None:
        return self._definitions.get(name)

    def __contains__(self, name: str) -> bool:
        return name in self._definitions

    def names(self) -> list[str]:
        return list(self._definitions)

    def list(self) -> list[ToolDefinition]:
        return list(self._definitions.values())

    def specs(self) -> list[ToolSpec]:
        return [d.to_spec() for d in self._definitions.values()]

    def risk_of(self, name: str) -> str | None:
        definition = self._definitions.get(name)
        return definition.risk if definition is not None else None

    def execute(self, action: Action) -> str:
        definition = self._definitions.get(action.tool)
        if definition is None:
            return f"unknown tool: {action.tool}"
        args = action.args if isinstance(action.args, dict) else {}
        missing = [k for k in definition.required_args if k not in args]
        if missing:
            need = ", ".join(definition.required_args)
            miss = ", ".join(missing)
            return (
                f"error: {action.tool} missing required argument(s): {miss}. "
                f"Required: {need}."
            )
        if definition.handler is None:
            return f"error: tool {action.tool} has no handler"
        try:
            return str(definition.handler(action))
        except (OSError, KeyError, TypeError, ValueError) as exc:
            return f"error: {exc}"


def build_default_registry(
    root: Path,
    execution: ExecutionConfig | None = None,
) -> ToolRegistry:
    root = root.resolve()
    exec_cfg = execution or ExecutionConfig()
    registry = ToolRegistry()

    def _read_file(action: Action) -> str:
        return fs.read_file(root, str(action.args["path"]))

    def _write_file(action: Action) -> str:
        return fs.write_file(
            root, str(action.args["path"]), str(action.args["content"])
        )

    def _apply_patch(action: Action) -> str:
        args = action.args
        return patch.apply_patch(
            root,
            str(args["path"]),
            str(args["old_text"]),
            str(args["new_text"]),
            replace_all=bool(args.get("replace_all", False)),
        )

    def _list_dir(action: Action) -> str:
        return fs.list_dir(root, str(action.args.get("path", ".")))

    def _run_shell(action: Action) -> str:
        command = str(action.args["command"])
        if exec_cfg.backend == "docker":
            return docker_executor.run_in_docker(
                root,
                command,
                image=exec_cfg.docker_image,
                memory=exec_cfg.docker_memory,
                cpus=exec_cfg.docker_cpus,
                timeout_sec=exec_cfg.timeout_sec,
                max_output_bytes=exec_cfg.max_output_bytes,
            )
        return shell.run_shell(
            root,
            command,
            timeout_sec=exec_cfg.timeout_sec,
            max_output_bytes=exec_cfg.max_output_bytes,
        )

    def _run_tests(action: Action) -> str:
        return tests_runner.run_tests(
            root, str(action.args.get("command", "pytest -q"))
        )

    def _grep_search(action: Action) -> str:
        args = action.args
        return fs.grep_search(
            root,
            str(args["pattern"]),
            path=str(args.get("path", ".")),
            include=str(args.get("include", "*")),
            max_results=int(args.get("max_results", 50)),
        )

    def _find_files(action: Action) -> str:
        args = action.args
        return fs.find_files(
            root,
            pattern=str(args.get("pattern", "*")),
            path=str(args.get("path", ".")),
            max_results=int(args.get("max_results", 100)),
        )

    definitions = [
        ToolDefinition(
            "read_file",
            BUILTIN_TOOL_SPECS[0].description,
            BUILTIN_TOOL_SPECS[0].parameters,
            risk="read",
            handler=_read_file,
            required_args=("path",),
        ),
        ToolDefinition(
            "write_file",
            BUILTIN_TOOL_SPECS[1].description,
            BUILTIN_TOOL_SPECS[1].parameters,
            risk="write",
            handler=_write_file,
            required_args=("path", "content"),
        ),
        ToolDefinition(
            "apply_patch",
            BUILTIN_TOOL_SPECS[2].description,
            BUILTIN_TOOL_SPECS[2].parameters,
            risk="write",
            handler=_apply_patch,
            required_args=("path", "old_text", "new_text"),
        ),
        ToolDefinition(
            "list_dir",
            BUILTIN_TOOL_SPECS[3].description,
            BUILTIN_TOOL_SPECS[3].parameters,
            risk="read",
            handler=_list_dir,
        ),
        ToolDefinition(
            "run_shell",
            BUILTIN_TOOL_SPECS[4].description,
            BUILTIN_TOOL_SPECS[4].parameters,
            risk="exec",
            handler=_run_shell,
            required_args=("command",),
        ),
        ToolDefinition(
            "run_tests",
            BUILTIN_TOOL_SPECS[5].description,
            BUILTIN_TOOL_SPECS[5].parameters,
            risk="exec",
            handler=_run_tests,
        ),
        ToolDefinition(
            "grep_search",
            BUILTIN_TOOL_SPECS[6].description,
            BUILTIN_TOOL_SPECS[6].parameters,
            risk="read",
            handler=_grep_search,
            required_args=("pattern",),
        ),
        ToolDefinition(
            "find_files",
            BUILTIN_TOOL_SPECS[7].description,
            BUILTIN_TOOL_SPECS[7].parameters,
            risk="read",
            handler=_find_files,
        ),
    ]
    for definition in definitions:
        registry.register(definition)
    return registry
