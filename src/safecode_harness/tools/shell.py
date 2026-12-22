from __future__ import annotations

import os
import re
import signal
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


def decode_bytes(data: bytes | str | None) -> str:
    if not data:
        return ""
    if isinstance(data, str):
        return data
    for enc in ("utf-8", "gbk", "cp936", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def truncate_output(text: str, max_bytes: int = 16384) -> str:
    """Keep head and tail of output when its UTF-8 size exceeds max_bytes."""
    if max_bytes <= 0:
        return text
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    head_len = max_bytes // 2
    tail_len = max_bytes - head_len
    dropped = len(raw) - max_bytes
    head = raw[:head_len].decode("utf-8", errors="ignore")
    tail = raw[-tail_len:].decode("utf-8", errors="ignore") if tail_len > 0 else ""
    return f"{head}\n... [truncated {dropped} bytes] ...\n{tail}"


def _kill_process_tree(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=5,
            )
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_process_with_limits(
    cmd: str | list[str],
    *,
    cwd: Path,
    shell: bool,
    timeout_sec: float = 30.0,
    max_output_bytes: int = 16384,
) -> tuple[str, str, int, bool]:
    """Execute a subprocess with process-group timeout kill and output truncation."""
    popen_kwargs: dict[str, object] = {
        "cwd": cwd,
        "shell": shell,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(cmd, **popen_kwargs)  # type: ignore[arg-type]
    timed_out = False
    try:
        out_bytes, err_bytes = proc.communicate(timeout=timeout_sec)
        returncode = proc.returncode if proc.returncode is not None else 0
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_process_tree(proc)
        try:
            out_bytes, err_bytes = proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            out_bytes, err_bytes = b"", b""
        returncode = 124

    stdout = truncate_output(decode_bytes(out_bytes), max_output_bytes)
    stderr = truncate_output(decode_bytes(err_bytes), max_output_bytes)
    return stdout, stderr, returncode, timed_out


def run_shell(
    root: Path,
    command: str,
    *,
    timeout_sec: float = 30.0,
    max_output_bytes: int = 16384,
) -> str:
    command = normalize_shell_command(command)
    stdout, stderr, returncode, timed_out = run_process_with_limits(
        command,
        cwd=root,
        shell=True,
        timeout_sec=timeout_sec,
        max_output_bytes=max_output_bytes,
    )
    parts: list[str] = []
    if timed_out:
        parts.append(f"error: command timed out after {timeout_sec}s and was terminated")
    if stdout:
        parts.append(f"stdout:\n{stdout.rstrip()}")
    if stderr:
        parts.append(f"stderr:\n{stderr.rstrip()}")
    parts.append(f"exit_code: {returncode}")
    return "\n".join(parts)
