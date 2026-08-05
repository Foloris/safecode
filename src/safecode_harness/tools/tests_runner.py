from __future__ import annotations

import json
import subprocess
from pathlib import Path

from safecode_harness.feedback.test_feedback import summarize


def run_tests(root: Path, command: str = "pytest -q") -> str:
    result = subprocess.run(
        command,
        cwd=root,
        shell=True,
        capture_output=True,
        text=True,
    )
    parts: list[str] = []
    if result.stdout:
        parts.append(f"stdout:\n{result.stdout.rstrip()}")
    if result.stderr:
        parts.append(f"stderr:\n{result.stderr.rstrip()}")
    parts.append(f"exit_code: {result.returncode}")
    summary = summarize(result.stdout, result.stderr, result.returncode)
    parts.append(f"feedback:\n{json.dumps(summary)}")
    return "\n".join(parts)
