from __future__ import annotations

from pathlib import Path

from safecode_harness.tools.paths import resolve_in_workspace


def apply_patch(
    root: Path,
    path: str,
    old_text: str,
    new_text: str,
    replace_all: bool = False,
) -> str:
    """Apply a surgical text replacement inside a workspace file."""
    if not old_text:
        return "error: old_text must not be empty."
    target = resolve_in_workspace(root, path)
    if not target.exists():
        return f"error: file not found: {path!r}"
    if target.is_dir():
        return f"error: target path is a directory: {path!r}"

    content = target.read_text(encoding="utf-8")
    count = content.count(old_text)
    if count == 0:
        return f"error: old_text not found in {path}"
    if count > 1 and not replace_all:
        return (
            f"error: old_text matched {count} times in {path}; "
            "provide more context or set replace_all=true."
        )

    if replace_all:
        updated = content.replace(old_text, new_text)
        replaced = count
    else:
        updated = content.replace(old_text, new_text, 1)
        replaced = 1

    target.write_text(updated, encoding="utf-8")
    line_delta = updated.count("\n") - content.count("\n")
    sign = "+" if line_delta >= 0 else ""
    return (
        f"patched {path} ({replaced} replacement(s), line delta: {sign}{line_delta})"
    )
