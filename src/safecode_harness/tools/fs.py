from __future__ import annotations

from pathlib import Path


def resolve_in_workspace(root: Path, raw: str) -> Path:
    """Resolve a tool path against workspace root.

    Strips a redundant leading prefix that repeats the workspace path
    (common LLM mistake: path='examples/sandbox_repo' when cwd is already that).
    """
    root = root.resolve()
    text = (raw or ".").strip() or "."
    p = Path(text)
    if p.is_absolute():
        return p

    parts = list(p.parts)
    while parts and parts[0] in {".", ""}:
        parts = parts[1:]

    root_parts = root.parts
    for i in range(len(root_parts)):
        suffix = root_parts[i:]
        n = len(suffix)
        if n and len(parts) >= n and tuple(parts[:n]) == suffix:
            parts = parts[n:]
            break
    else:
        if parts and parts[0] == root.name:
            parts = parts[1:]

    rel = Path(*parts) if parts else Path(".")
    return root / rel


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
