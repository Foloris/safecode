from __future__ import annotations

from pathlib import Path

from safecode_harness.models import Action
from safecode_harness.tools import fs, shell


class ToolRouter:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def execute(self, action: Action) -> str:
        tool = action.tool
        args = action.args

        if tool == "read_file":
            return fs.read_file(self.root, args["path"])
        if tool == "write_file":
            return fs.write_file(self.root, args["path"], args["content"])
        if tool == "list_dir":
            return fs.list_dir(self.root, args.get("path", "."))
        if tool == "run_shell":
            return shell.run_shell(self.root, args["command"])

        return f"unknown tool: {tool}"
