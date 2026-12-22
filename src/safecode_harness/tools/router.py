from __future__ import annotations

from pathlib import Path

from safecode_harness.config import ExecutionConfig
from safecode_harness.models import Action
from safecode_harness.tools import docker_executor, fs, patch, shell, tests_runner

_REQUIRED_ARGS: dict[str, tuple[str, ...]] = {
    "read_file": ("path",),
    "write_file": ("path", "content"),
    "apply_patch": ("path", "old_text", "new_text"),
    "run_shell": ("command",),
}


class ToolRouter:
    def __init__(
        self,
        root: Path,
        execution: ExecutionConfig | None = None,
    ) -> None:
        self.root = root.resolve()
        self.execution = execution or ExecutionConfig()

    def execute(self, action: Action) -> str:
        tool = action.tool
        args = action.args if isinstance(action.args, dict) else {}
        missing = [k for k in _REQUIRED_ARGS.get(tool, ()) if k not in args]
        if missing:
            need = ", ".join(_REQUIRED_ARGS[tool])
            miss = ", ".join(missing)
            return (
                f"error: {tool} missing required argument(s): {miss}. "
                f"Required: {need}."
            )
        try:
            if tool == "read_file":
                return fs.read_file(self.root, str(args["path"]))
            if tool == "write_file":
                return fs.write_file(
                    self.root, str(args["path"]), str(args["content"])
                )
            if tool == "apply_patch":
                return patch.apply_patch(
                    self.root,
                    str(args["path"]),
                    str(args["old_text"]),
                    str(args["new_text"]),
                    replace_all=bool(args.get("replace_all", False)),
                )
            if tool == "list_dir":
                return fs.list_dir(self.root, str(args.get("path", ".")))
            if tool == "run_shell":
                command = str(args["command"])
                if self.execution.backend == "docker":
                    return docker_executor.run_in_docker(
                        self.root,
                        command,
                        image=self.execution.docker_image,
                        memory=self.execution.docker_memory,
                        cpus=self.execution.docker_cpus,
                        timeout_sec=self.execution.timeout_sec,
                        max_output_bytes=self.execution.max_output_bytes,
                    )
                return shell.run_shell(
                    self.root,
                    command,
                    timeout_sec=self.execution.timeout_sec,
                    max_output_bytes=self.execution.max_output_bytes,
                )
            if tool == "run_tests":
                return tests_runner.run_tests(
                    self.root, str(args.get("command", "pytest -q"))
                )
            return f"unknown tool: {tool}"
        except (OSError, KeyError, TypeError, ValueError) as exc:
            return f"error: {exc}"
