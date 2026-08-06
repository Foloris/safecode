from __future__ import annotations

from pathlib import Path

from safecode_harness.tools.paths import resolve_in_workspace


def read_file(root: Path, path: str) -> str:
    target = resolve_in_workspace(root, path)
    return target.read_text(encoding="utf-8")


def write_file(root: Path, path: str, content: str) -> str:
    target = resolve_in_workspace(root, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"wrote {path}"


def list_dir(root: Path, path: str = ".") -> str:
    target = resolve_in_workspace(root, path)
    if not target.exists():
        return (
            f"error: path not found: {path!r} "
            f"(resolved under workspace to {target}). "
            "Use path='.' for the workspace root; paths are relative to the workspace."
        )
    if not target.is_dir():
        return f"error: not a directory: {path!r}"
    entries = sorted(target.iterdir(), key=lambda p: p.name)
    return "\n".join(e.name for e in entries) if entries else "(empty)"
