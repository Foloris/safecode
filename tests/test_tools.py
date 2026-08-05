from pathlib import Path

from safecode_harness.models import Action
from safecode_harness.tools.router import ToolRouter


def test_write_and_read(tmp_path: Path):
    r = ToolRouter(tmp_path)
    r.execute(Action("1", "write_file", {"path": "a.txt", "content": "hi"}))
    out = r.execute(Action("2", "read_file", {"path": "a.txt"}))
    assert out == "hi"


def test_shell_echo(tmp_path: Path):
    r = ToolRouter(tmp_path)
    out = r.execute(Action("3", "run_shell", {"command": "python -c \"print(40+2)\""}))
    assert "42" in out
