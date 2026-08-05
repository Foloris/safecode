from __future__ import annotations

from pathlib import Path


def _resolve(root: Path, raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (root / p)


def read_file(root: Path, path: str) -> str:
    target = _resolve(root, path)
    return target.read_text(encoding="utf-8")


def write_file(root: Path, path: str, content: str) -> str:
    target = _resolve(root, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"wrote {path}"


def list_dir(root: Path, path: str = ".") -> str:
    target = _resolve(root, path)
    entries = sorted(target.iterdir(), key=lambda p: p.name)
    return "\n".join(e.name for e in entries)
