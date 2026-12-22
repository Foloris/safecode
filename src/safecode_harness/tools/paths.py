from __future__ import annotations

from pathlib import Path


def resolve_in_workspace(root: Path, raw: str) -> Path:
    """Resolve a tool path against workspace root.

    Models often pass repo-relative paths like ``examples/sandbox_repo`` even when
    the workspace *is* already that directory. Strip a leading suffix that duplicates
    the workspace path so listing/writing does not nest incorrectly.
    """
    root = root.resolve()
    text = (raw or ".").strip() or "."
    p = Path(text)
    if p.is_absolute():
        resolved = p.resolve()
        try:
            resolved.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"path escapes workspace: {raw}") from exc
        return resolved

    norm = text.replace("\\", "/").strip()
    while norm.startswith("./"):
        norm = norm[2:]
    if not norm or norm == ".":
        return root

    parts = tuple(part for part in Path(norm).parts if part not in ("", "."))
    if not parts:
        return root

    root_parts = root.parts
    for n in range(len(root_parts), 0, -1):
        suffix = root_parts[-n:]
        if parts[:n] != suffix:
            continue
        rest = parts[n:]
        return root if not rest else root.joinpath(*rest)

    return root.joinpath(*parts)
