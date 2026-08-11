from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

_UNIX_PROG = re.compile(r"(?<![\w./])\./([A-Za-z0-9_.-]+)")


def normalize_shell_command(command: str) -> str:
    """Rewrite common Unix-only invocations for Windows cmd.exe."""
    if sys.platform != "win32":
        return command

    def repl(match: re.Match[str]) -> str:
        name = match.group(1)
        if name.endswith(".exe"):
            return name
        return f"{name}.exe"

    return _UNIX_PROG.sub(repl, command)


def _decode(data: bytes) -> str:
    if not data:
        return ""
    for enc in ("utf-8", "gbk", "cp936", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def run_shell(root: Path, command: str) -> str:
    command = normalize_shell_command(command)
    result = subprocess.run(
        command,
        cwd=root,
        shell=True,
        capture_output=True,
    )
    stdout = _decode(result.stdout)
    stderr = _decode(result.stderr)
    parts: list[str] = []
    if stdout:
        parts.append(f"stdout:\n{stdout.rstrip()}")
    if stderr:
        parts.append(f"stderr:\n{stderr.rstrip()}")
    parts.append(f"exit_code: {result.returncode}")
    return "\n".join(parts)
