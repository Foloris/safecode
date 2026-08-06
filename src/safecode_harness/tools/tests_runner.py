from __future__ import annotations

import json
import subprocess
from pathlib import Path

from safecode_harness.feedback.test_feedback import summarize


def _decode(data: bytes) -> str:
    if not data:
        return ""
    for enc in ("utf-8", "gbk", "cp936", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def run_tests(root: Path, command: str = "pytest -q") -> str:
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
    summary = summarize(stdout, stderr, result.returncode)
    parts.append(f"feedback:\n{json.dumps(summary)}")
    return "\n".join(parts)
