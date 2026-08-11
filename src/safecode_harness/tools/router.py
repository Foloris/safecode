from __future__ import annotations

from pathlib import Path

from safecode_harness.models import Action
from safecode_harness.tools import fs, shell, tests_runner

_REQUIRED_ARGS: dict[str, tuple[str, ...]] = {
    "read_file": ("path",),
    "write_file": ("path", "content"),
    "run_shell": ("command",),
}


class ToolRouter:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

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
            if tool == "list_dir":
                return fs.list_dir(self.root, str(args.get("path", ".")))
            if tool == "run_shell":
                return shell.run_shell(self.root, str(args["command"]))
            if tool == "run_tests":
                return tests_runner.run_tests(
                    self.root, str(args.get("command", "pytest -q"))
                )
            return f"unknown tool: {tool}"
        except (OSError, KeyError, TypeError, ValueError) as exc:
            return f"error: {exc}"
