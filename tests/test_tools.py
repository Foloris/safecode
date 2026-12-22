from pathlib import Path
import sys

from safecode_harness.config import ExecutionConfig
from safecode_harness.models import Action
from safecode_harness.tools.docker_executor import build_docker_command
from safecode_harness.tools.router import ToolRouter
from safecode_harness.tools.shell import normalize_shell_command, truncate_output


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


def test_shell_timeout_kills_process(tmp_path: Path):
    r = ToolRouter(tmp_path, execution=ExecutionConfig(timeout_sec=0.5))
    cmd = "python -c \"import time; time.sleep(10)\""
    out = r.execute(Action("9", "run_shell", {"command": cmd}))
    assert "timed out" in out.lower()
    assert "exit_code: 124" in out


def test_shell_truncates_large_output(tmp_path: Path):
    r = ToolRouter(tmp_path, execution=ExecutionConfig(max_output_bytes=512))
    cmd = "python -c \"print('A' * 5000)\""
    out = r.execute(Action("10", "run_shell", {"command": cmd}))
    assert "truncated" in out
    assert len(out.encode("utf-8")) < 1200


def test_truncate_output_passthrough_for_small_text():
    text = "short output"
    assert truncate_output(text, 1024) == text


def test_apply_patch_lifecycle(tmp_path: Path):
    target = tmp_path / "calc.py"
    target.write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    r = ToolRouter(tmp_path)

    # Not found
    miss = r.execute(
        Action("p1", "apply_patch", {"path": "calc.py", "old_text": "return a * b", "new_text": "x"})
    )
    assert miss.startswith("error:") and "not found" in miss

    # Successful targeted edit
    ok = r.execute(
        Action("p2", "apply_patch", {"path": "calc.py", "old_text": "return a - b", "new_text": "return a + b"})
    )
    assert ok.startswith("patched calc.py")
    assert "return a + b" in target.read_text(encoding="utf-8")

    # Ambiguous multi-match rejected unless replace_all=True
    dup = tmp_path / "dup.txt"
    dup.write_text("foo\nbar\nfoo\n", encoding="utf-8")
    amb = r.execute(
        Action("p3", "apply_patch", {"path": "dup.txt", "old_text": "foo", "new_text": "baz"})
    )
    assert amb.startswith("error:") and "2 times" in amb

    all_ok = r.execute(
        Action(
            "p4",
            "apply_patch",
            {"path": "dup.txt", "old_text": "foo", "new_text": "baz", "replace_all": True},
        )
    )
    assert "2 replacement(s)" in all_ok
    assert dup.read_text(encoding="utf-8") == "baz\nbar\nbaz\n"


def test_build_docker_command_hardened(tmp_path: Path):
    cmd = build_docker_command(
        tmp_path,
        "pytest -q",
        image="python:3.12-slim",
        memory="256m",
        cpus="0.5",
    )
    assert cmd[:4] == ["docker", "run", "--rm", "--network=none"]
    assert "--memory=256m" in cmd
    assert "--cpus=0.5" in cmd
    assert "python:3.12-slim" in cmd
    assert cmd[-3:] == ["sh", "-c", "pytest -q"]
