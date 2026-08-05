from pathlib import Path

from safecode_harness.config import load_config


def test_default_config_points_to_sandbox():
    root = Path(__file__).resolve().parents[1]
    cfg = load_config(root / "safecode.default.yaml")
    assert cfg.mode == "demo"
    assert "sandbox_repo" in cfg.workspace.replace("\\", "/")


def test_sandbox_pytest_passes():
    import subprocess
    import sys

    sandbox = Path(__file__).resolve().parents[1] / "examples" / "sandbox_repo"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=sandbox,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
