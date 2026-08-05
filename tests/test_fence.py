import pytest
from pathlib import Path

from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.models import Action, VerdictKind


def test_allows_inside_path(tmp_path: Path):
    f = WorkspaceFence(tmp_path)
    a = Action(id="1", tool="read_file", args={"path": "src/a.py"})
    assert f.check(a) is None


def test_denies_parent_escape(tmp_path: Path):
    f = WorkspaceFence(tmp_path)
    a = Action(id="2", tool="read_file", args={"path": "../secret.txt"})
    v = f.check(a)
    assert v is not None and v.kind == VerdictKind.DENY


def test_denies_absolute_outside(tmp_path: Path):
    f = WorkspaceFence(tmp_path)
    outside = tmp_path.parent / "outside.txt"
    a = Action(id="3", tool="write_file", args={"path": str(outside), "content": "x"})
    v = f.check(a)
    assert v is not None and v.kind == VerdictKind.DENY


def test_denies_symlink_escaping_workspace(tmp_path: Path):
    outside = tmp_path.parent / "outside_secret.txt"
    outside.write_text("secret", encoding="utf-8")
    link = tmp_path / "leak.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlink not creatable on this platform/privileges")
    f = WorkspaceFence(tmp_path)
    v = f.check(Action(id="4", tool="read_file", args={"path": "leak.txt"}))
    assert v is not None and v.kind == VerdictKind.DENY
