from __future__ import annotations

import shutil
from pathlib import Path

from safecode_harness.tools.shell import run_process_with_limits


def build_docker_command(
    root: Path,
    command: str,
    *,
    image: str = "python:3.12-slim",
    memory: str = "512m",
    cpus: str = "1.0",
    pids_limit: int = 64,
    read_only_root: bool = True,
) -> list[str]:
    """Build a hardened, network-isolated Docker sandbox command."""
    resolved = str(root.resolve())
    args = [
        "docker",
        "run",
        "--rm",
        "--network=none",
        f"--memory={memory}",
        f"--cpus={cpus}",
        f"--pids-limit={pids_limit}",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
    ]
    if read_only_root:
        args.extend(["--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m"])
    args.extend(
        [
            "-v",
            f"{resolved}:/workspace",
            "-w",
            "/workspace",
            image,
            "sh",
            "-c",
            command,
        ]
    )
    return args


def run_in_docker(
    root: Path,
    command: str,
    *,
    image: str = "python:3.12-slim",
    memory: str = "512m",
    cpus: str = "1.0",
    pids_limit: int = 64,
    read_only_root: bool = True,
    timeout_sec: float = 30.0,
    max_output_bytes: int = 16384,
) -> str:
    if shutil.which("docker") is None:
        return "error: docker backend selected but 'docker' CLI was not found on PATH."
    cmd = build_docker_command(
        root,
        command,
        image=image,
        memory=memory,
        cpus=cpus,
        pids_limit=pids_limit,
        read_only_root=read_only_root,
    )
    stdout, stderr, returncode, timed_out = run_process_with_limits(
        cmd,
        cwd=root,
        shell=False,
        timeout_sec=timeout_sec,
        max_output_bytes=max_output_bytes,
    )
    parts: list[str] = []
    if timed_out:
        parts.append(
            f"error: docker command timed out after {timeout_sec}s and was terminated"
        )
    if stdout:
        parts.append(f"stdout:\n{stdout.rstrip()}")
    if stderr:
        parts.append(f"stderr:\n{stderr.rstrip()}")
    parts.append(f"exit_code: {returncode}")
    return "\n".join(parts)
