from __future__ import annotations

from pathlib import Path

_SKIP_DIRS = {
    ".safecode",
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    ".pytest_cache",
    ".mypy_cache",
}
_SKIP_SUFFIXES = {".pyc", ".pyo", ".exe", ".dll", ".so", ".o", ".obj", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".zip", ".7z", ".rar"}
_MAX_FILE_BYTES = 256_000
_MAX_FILES = 300


def _iter_text_files(root: Path):
    root = root.resolve()
    count = 0
    for path in root.rglob("*"):
        if count >= _MAX_FILES:
            break
        if not path.is_file():
            continue
        try:
            rel_parts = path.relative_to(root).parts
        except ValueError:
            continue
        if any(part in _SKIP_DIRS for part in rel_parts):
            continue
        if path.suffix.lower() in _SKIP_SUFFIXES:
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size > _MAX_FILE_BYTES:
            continue
        count += 1
        yield path, path.relative_to(root).as_posix()


def capture_workspace(root: Path) -> dict[str, str]:
    """Capture text files under workspace for later restore."""
    root = root.resolve()
    snapshot: dict[str, str] = {}
    for path, rel in _iter_text_files(root):
        try:
            snapshot[rel] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    return snapshot


def restore_workspace(root: Path, snapshot: dict[str, str]) -> dict[str, int]:
    """Restore workspace text files to a previous snapshot.

    Overwrites snapshot files and deletes tracked text files that did not exist
    in the snapshot (created during the turn).
    """
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    current = capture_workspace(root)
    written = 0
    deleted = 0
    for rel, content in snapshot.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        written += 1
    for rel in current:
        if rel in snapshot:
            continue
        target = root / rel
        try:
            target.unlink()
            deleted += 1
        except OSError:
            continue
    return {"written": written, "deleted": deleted}
