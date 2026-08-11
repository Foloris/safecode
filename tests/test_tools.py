from pathlib import Path
import sys

from safecode_harness.models import Action
from safecode_harness.tools.router import ToolRouter
from safecode_harness.tools.shell import normalize_shell_command


def test_normalize_shell_command_rewrites_dot_slash_on_windows():
    cmd = "gcc -o alu alu.c && ./alu"
    if sys.platform == "win32":
        assert normalize_shell_command(cmd) == "gcc -o alu alu.c && alu.exe"
    else:
        assert normalize_shell_command(cmd) == cmd


def test_write_and_read(tmp_path: Path):
    r = ToolRouter(tmp_path)
    r.execute(Action("1", "write_file", {"path": "a.txt", "content": "hi"}))
    out = r.execute(Action("2", "read_file", {"path": "a.txt"}))
    assert out == "hi"


def test_shell_echo(tmp_path: Path):
    r = ToolRouter(tmp_path)
    out = r.execute(Action("3", "run_shell", {"command": "python -c \"print(40+2)\""}))
    assert "42" in out


def test_shell_utf8_stdout(tmp_path: Path):
    r = ToolRouter(tmp_path)
    # UTF-8 bytes that break default GBK decoding on Windows (e.g. ✓ = e2 9c 93)
    cmd = "python -c \"import sys; sys.stdout.buffer.write('通过 ✓\\n'.encode('utf-8'))\""
    out = r.execute(Action("4", "run_shell", {"command": cmd}))
    assert "通过" in out
    assert "exit_code: 0" in out


def test_list_dir_strips_redundant_workspace_prefix(tmp_path: Path):
    nested = tmp_path / "examples" / "sandbox_repo"
    nested.mkdir(parents=True)
    (nested / "hello.py").write_text("x", encoding="utf-8")
    r = ToolRouter(nested)
    out = r.execute(
        Action("5", "list_dir", {"path": "examples/sandbox_repo"})
    )
    assert "hello.py" in out
    assert "error:" not in out


def test_list_dir_missing_path_returns_message(tmp_path: Path):
    r = ToolRouter(tmp_path)
    out = r.execute(Action("6", "list_dir", {"path": "no_such_dir"}))
    assert out.startswith("error:")
    assert "not found" in out


def test_write_file_missing_path_returns_error(tmp_path: Path):
    r = ToolRouter(tmp_path)
    out = r.execute(Action("7", "write_file", {"content": "only content"}))
    assert out.startswith("error:")
    assert "path" in out
    assert "missing" in out.lower()


def test_write_file_missing_content_returns_error(tmp_path: Path):
    r = ToolRouter(tmp_path)
    out = r.execute(Action("8", "write_file", {"path": "a.txt"}))
    assert out.startswith("error:")
    assert "content" in out
