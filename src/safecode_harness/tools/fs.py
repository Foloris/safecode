from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

from safecode_harness.governance.guardrail import DEFAULT_SENSITIVE_READ_PATTERNS
from safecode_harness.tools.paths import resolve_in_workspace

_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", ".pytest_cache"}
_SENSITIVE_READ_RE = [re.compile(p, re.I) for p in DEFAULT_SENSITIVE_READ_PATTERNS]


def _is_sensitive_path(rel_posix: str) -> bool:
    return any(pat.search(rel_posix) for pat in _SENSITIVE_READ_RE)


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


def grep_search(
    root: Path,
    pattern: str,
    path: str = ".",
    include: str = "*",
    max_results: int = 50,
) -> str:
    """Regex search inside workspace files, skipping noise dirs, binaries, and sensitive files."""
    if not pattern:
        return "error: grep_search pattern must not be empty"
    try:
        regex = re.compile(pattern)
    except re.error as exc:
        return f"error: invalid regex pattern {pattern!r}: {exc}"

    resolved_root = root.resolve()
    target = resolve_in_workspace(resolved_root, path)
    if not target.exists():
        return f"error: path not found: {path!r}"
    limit = max(1, min(int(max_results), 200))
    matches: list[str] = []

    def _scan_file(file_path: Path) -> None:
        if len(matches) >= limit:
            return
        try:
            rel = file_path.resolve().relative_to(resolved_root).as_posix()
        except ValueError:
            return
        if _is_sensitive_path(rel):
            return
        if include and include != "*" and not fnmatch.fnmatch(file_path.name, include):
            return
        try:
            raw = file_path.read_bytes()
        except OSError:
            return
        if b"\x00" in raw[:4096]:
            return
        text = raw.decode("utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                snippet = line if len(line) <= 200 else line[:200] + "…"
                matches.append(f"{rel}:{lineno}: {snippet}")
                if len(matches) >= limit:
                    return

    if target.is_file():
        _scan_file(target)
    else:
        for dirpath, dirnames, filenames in os.walk(target):
            dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
            for fname in sorted(filenames):
                _scan_file(Path(dirpath) / fname)
                if len(matches) >= limit:
                    break
            if len(matches) >= limit:
                break

    if not matches:
        return "(no matches)"
    return "\n".join(matches)


def find_files(
    root: Path,
    pattern: str = "*",
    path: str = ".",
    max_results: int = 100,
) -> str:
    """List workspace files matching a glob pattern, skipping noise dirs."""
    resolved_root = root.resolve()
    target = resolve_in_workspace(resolved_root, path)
    if not target.exists():
        return f"error: path not found: {path!r}"
    limit = max(1, min(int(max_results), 500))
    glob = pattern or "*"
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            try:
                rel = fpath.resolve().relative_to(resolved_root).as_posix()
            except ValueError:
                continue
            if fnmatch.fnmatch(fname, glob) or fnmatch.fnmatch(rel, glob):
                found.append(rel)
                if len(found) >= limit:
                    break
        if len(found) >= limit:
            break
    if not found:
        return "(no files matched)"
    return "\n".join(found)
